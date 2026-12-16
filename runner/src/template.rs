//! The template format written by the Python side (src/template_scraper/template.py).
use std::collections::BTreeMap;

use serde::Deserialize;

#[derive(Debug, Deserialize, Clone)]
pub struct FieldRule {
    pub name: String,
    pub selector: String,
    #[serde(default = "text_attr")]
    pub attr: String,
    pub regex: Option<String>,
    #[serde(rename = "type", default = "string_type")]
    pub kind: String,
    pub multiply: Option<f64>,
    // Keys keep template order (serde_json preserve_order): the whole-word fallback checks them in order.
    pub map: Option<serde_json::Map<String, serde_json::Value>>,
    pub true_values: Option<Vec<String>>,
    pub date_format: Option<String>,
    // Read for completeness; required-field checks run on the Python side from the fill rates.
    #[serde(default = "yes")]
    #[allow(dead_code)]
    pub required: bool,
}

#[derive(Debug, Deserialize, Clone)]
pub struct Template {
    pub item_selector: String,
    pub fields: Vec<FieldRule>,
    pub next_page_selector: Option<String>,
    #[serde(default = "http_render")]
    pub render: String,
}

fn text_attr() -> String {
    "text".into()
}
fn string_type() -> String {
    "string".into()
}
fn http_render() -> String {
    "http".into()
}
fn yes() -> bool {
    true
}

pub type Record = BTreeMap<String, serde_json::Value>;
