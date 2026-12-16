"""Python runner: applies a template to HTML with selectolax (lexbor). The Rust runner implements
the same rules; tests/test_parity.py checks both give the same records on every corpus page."""

from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache
from typing import Any

from selectolax.lexbor import LexborHTMLParser, LexborNode

from .template import FieldRule, Template

_WS = re.compile(r"\s+")
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


@lru_cache(maxsize=512)
def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern)


def raw_value(item: LexborNode, rule: FieldRule) -> str | None:
    node = item if not rule.selector.strip() else item.css_first(rule.selector)
    if node is None:
        return None
    if rule.attr == "text":
        # Text nodes joined with a space, whitespace collapsed (the Rust runner does the same).
        value = _WS.sub(" ", node.text(deep=True, separator=" ")).strip()
    else:
        value = node.attributes.get(rule.attr)
        if value is None:
            return None
        value = _WS.sub(" ", value).strip()
    return value


def map_value(value: str, mapping: dict[str, str]) -> str:
    """Exact key first; else the first key (in template order) found as a whole word in the value."""
    if value in mapping:
        return mapping[value]
    words = set(re.findall(r"[\w-]+", value))
    for k, v in mapping.items():
        if k in words:
            return v
    return value


def convert(raw: str | None, rule: FieldRule) -> Any:
    if raw is None:
        return False if rule.type == "boolean" and rule.true_values else None
    value = raw
    if rule.regex:
        m = _rx(rule.regex).search(value)
        if not m:
            return False if rule.type == "boolean" and rule.true_values else None
        # The first capture group that matched text (an optional "(\\$?)" group often matches nothing).
        value = next((g for g in m.groups() if g), m.group(0) if not m.groups() else "")
    if rule.map:
        value = map_value(value, rule.map)
    value = value.strip()
    t = rule.type
    if t == "boolean":
        if rule.true_values:
            return any(v.lower() in value.lower() for v in rule.true_values)
        return value.lower() in ("true", "yes", "1")
    if t in ("integer", "number"):
        m = _NUM.search(value.replace(",", "").replace(" ", ""))
        if not m:
            return None
        n = float(m.group(0)) * (rule.multiply or 1)
        return int(round(n)) if t == "integer" else round(n, 2)
    if t == "date":
        if rule.date_format:
            try:
                return datetime.strptime(value, rule.date_format).date().isoformat()
            except ValueError:
                return None
        return value[:10] if re.match(r"\d{4}-\d{2}-\d{2}", value) else None
    return value or None


def extract(html: str, template: Template) -> list[dict[str, Any]]:
    tree = LexborHTMLParser(html)
    out = []
    for item in tree.css(template.item_selector):
        out.append({r.name: convert(raw_value(item, r), r) for r in template.fields})
    return out


def next_page(html: str, template: Template) -> str | None:
    if not template.next_page_selector:
        return None
    node = LexborHTMLParser(html).css_first(template.next_page_selector)
    return node.attributes.get("href") if node is not None else None
