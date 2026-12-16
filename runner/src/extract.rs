//! Same rules as src/template_scraper/extract.py; tests/test_parity.py runs both on every corpus page.
use std::collections::HashMap;

use anyhow::{Context, Result};
use chrono::NaiveDate;
use fancy_regex::Regex as FancyRegex;
use regex::Regex;
use scraper::{ElementRef, Html, Selector};
use serde_json::{Number, Value};

use crate::template::{FieldRule, Record, Template};

/// A template with its selectors and regexes compiled once, reused for every page.
pub struct Compiled {
    pub template: Template,
    item: Selector,
    next: Option<Selector>,
    fields: Vec<(FieldRule, Option<Selector>, Option<FancyRegex>)>,
    ws: Regex,
    num: Regex,
    word: Regex,
    iso: Regex,
}

fn sel(s: &str) -> Result<Selector> {
    Selector::parse(s).map_err(|e| anyhow::anyhow!("bad selector {s:?}: {e}"))
}

impl Compiled {
    pub fn new(template: Template) -> Result<Self> {
        let item = sel(&template.item_selector)?;
        let next = template
            .next_page_selector
            .as_deref()
            .map(sel)
            .transpose()?;
        let mut fields = Vec::new();
        for f in &template.fields {
            let s = if f.selector.trim().is_empty() {
                None
            } else {
                Some(sel(&f.selector)?)
            };
            let r = f
                .regex
                .as_deref()
                .map(FancyRegex::new)
                .transpose()
                .with_context(|| format!("bad regex in {}", f.name))?;
            fields.push((f.clone(), s, r));
        }
        Ok(Self {
            template,
            item,
            next,
            fields,
            ws: Regex::new(r"\s+")?,
            num: Regex::new(r"-?\d+(?:\.\d+)?")?,
            word: Regex::new(r"[\w-]+")?,
            iso: Regex::new(r"^\d{4}-\d{2}-\d{2}")?,
        })
    }

    fn collapse(&self, s: &str) -> String {
        self.ws.replace_all(s, " ").trim().to_string()
    }

    fn raw(&self, item: ElementRef, rule: &FieldRule, s: &Option<Selector>) -> Option<String> {
        let node = match s {
            None => item,
            // The item itself first, then its descendants: the same order as the Python runner
            // (lexbor), so a rule like "[data-sku]" on the item element reads the item.
            Some(s) if s.matches(&item) => item,
            Some(s) => item.select(s).next()?,
        };
        if rule.attr == "text" {
            Some(self.collapse(&node.text().collect::<Vec<_>>().join(" ")))
        } else {
            node.value().attr(&rule.attr).map(|v| self.collapse(v))
        }
    }

    fn map_value(&self, value: String, map: &serde_json::Map<String, Value>) -> String {
        let as_str = |v: &Value| {
            v.as_str()
                .map(str::to_string)
                .unwrap_or_else(|| v.to_string())
        };
        if let Some(v) = map.get(&value) {
            return as_str(v);
        }
        let words: std::collections::HashSet<&str> =
            self.word.find_iter(&value).map(|m| m.as_str()).collect();
        for (k, v) in map {
            if words.contains(k.as_str()) {
                return as_str(v);
            }
        }
        value
    }

    fn convert(&self, raw: Option<String>, rule: &FieldRule, rx: &Option<FancyRegex>) -> Value {
        let bool_default = rule.kind == "boolean" && rule.true_values.is_some();
        let Some(mut value) = raw else {
            return if bool_default {
                Value::Bool(false)
            } else {
                Value::Null
            };
        };
        if let Some(rx) = rx {
            match rx.captures(&value).ok().flatten() {
                None => {
                    return if bool_default {
                        Value::Bool(false)
                    } else {
                        Value::Null
                    };
                }
                Some(c) => {
                    value = if c.len() > 1 {
                        (1..c.len())
                            .filter_map(|i| c.get(i))
                            .map(|m| m.as_str())
                            .find(|s| !s.is_empty())
                            .unwrap_or("")
                            .to_string()
                    } else {
                        c.get(0).map(|m| m.as_str().to_string()).unwrap_or_default()
                    };
                }
            }
        }
        if let Some(map) = &rule.map {
            value = self.map_value(value, map);
        }
        let value = value.trim().to_string();
        match rule.kind.as_str() {
            "boolean" => match &rule.true_values {
                Some(tv) => Value::Bool(
                    tv.iter()
                        .any(|t| value.to_lowercase().contains(&t.to_lowercase())),
                ),
                None => Value::Bool(matches!(
                    value.to_lowercase().as_str(),
                    "true" | "yes" | "1"
                )),
            },
            "integer" | "number" => {
                let cleaned = value.replace([',', ' '], "");
                let Some(m) = self.num.find(&cleaned) else {
                    return Value::Null;
                };
                let Ok(n) = m.as_str().parse::<f64>() else {
                    return Value::Null;
                };
                let n = n * rule.multiply.unwrap_or(1.0);
                if rule.kind == "integer" {
                    Value::Number(Number::from(n.round_ties_even() as i64))
                } else {
                    Number::from_f64((n * 100.0).round_ties_even() / 100.0)
                        .map(Value::Number)
                        .unwrap_or(Value::Null)
                }
            }
            "date" => match &rule.date_format {
                Some(fmt) => NaiveDate::parse_from_str(&value, &py_to_chrono(fmt))
                    .map(|d| Value::String(d.format("%Y-%m-%d").to_string()))
                    .unwrap_or(Value::Null),
                None if self.iso.is_match(&value) => Value::String(value[..10].to_string()),
                None => Value::Null,
            },
            _ => {
                if value.is_empty() {
                    Value::Null
                } else {
                    Value::String(value)
                }
            }
        }
    }

    pub fn extract(&self, html: &str) -> Vec<Record> {
        let doc = Html::parse_document(html);
        doc.select(&self.item)
            .map(|item| {
                self.fields
                    .iter()
                    .map(|(rule, s, rx)| {
                        (
                            rule.name.clone(),
                            self.convert(self.raw(item, rule, s), rule, rx),
                        )
                    })
                    .collect()
            })
            .collect()
    }

    pub fn next_page(&self, html: &str) -> Option<String> {
        let s = self.next.as_ref()?;
        let doc = Html::parse_document(html);
        doc.select(s)
            .next()
            .and_then(|n| n.value().attr("href"))
            .map(str::to_string)
    }
}

/// strptime and chrono share most directives; this maps the one Python accepts that chrono spells differently.
fn py_to_chrono(fmt: &str) -> String {
    fmt.replace("%-d", "%e")
}

/// Per-field fill rates over a run: the drift signal.
pub fn fill_rates(records: &[Record], fields: &[FieldRule]) -> HashMap<String, f64> {
    fields
        .iter()
        .map(|f| {
            let filled = records
                .iter()
                .filter(|r| r.get(&f.name).is_some_and(|v| !v.is_null() && v != ""))
                .count();
            (
                f.name.clone(),
                if records.is_empty() {
                    0.0
                } else {
                    filled as f64 / records.len() as f64
                },
            )
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_rule_matching_the_item_itself_reads_the_item_first() {
        let t: Template = serde_json::from_value(serde_json::json!({
            "item_selector": ".product",
            "fields": [{ "name": "sku", "selector": "[data-sku]", "attr": "data-sku" }]
        }))
        .unwrap();
        let c = Compiled::new(t).unwrap();
        let html = r#"<div class="product" data-sku="A1"><span data-sku="B2">x</span></div><div class="product" data-sku="C3"><b>y</b></div>"#;
        let skus: Vec<_> = c
            .extract(html)
            .iter()
            .map(|r| r["sku"].as_str().unwrap().to_string())
            .collect();
        assert_eq!(
            skus,
            ["A1", "C3"],
            "same order as the Python runner (lexbor)"
        );
    }
}
