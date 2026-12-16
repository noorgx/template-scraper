"""Template checks without labels: what the pipeline can know on a new site, and what drift
detection watches in production. Accuracy against ground truth lives in evals/score.py."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .template import TargetSchema, Template

MIN_REQUIRED_FILL = 0.98  # share of items where a required field has a value
MIN_ITEMS_PER_PAGE = 1


@dataclass
class Report:
    pages: int
    items: int
    fill: dict[str, float]
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def check(pages: list[list[dict[str, Any]]], template: Template, schema: TargetSchema) -> Report:
    items = [r for p in pages for r in p]
    names = {f.name for f in schema.fields}
    problems: list[str] = []
    missing = names - {f.name for f in template.fields}
    if missing:
        problems.append(f"template has no rule for: {', '.join(sorted(missing))}")
    empty_pages = sum(1 for p in pages if len(p) < MIN_ITEMS_PER_PAGE)
    if empty_pages:
        problems.append(f"item_selector matched nothing on {empty_pages} of {len(pages)} pages")
    fill = {n: (sum(1 for r in items if r.get(n) not in (None, "")) / len(items) if items else 0.0) for n in names}
    for f in schema.fields:
        if f.required and fill.get(f.name, 0) < MIN_REQUIRED_FILL:
            problems.append(f"{f.name} is empty on {round((1 - fill.get(f.name, 0)) * 100)}% of items")
        if not f.required and items and fill.get(f.name, 0) == 0:
            problems.append(f"{f.name} is never filled (expected on some items)")
    # Value shapes: truncated text, URLs in the wrong field.
    by_name = {f.name: f for f in schema.fields}
    for n, f in by_name.items():
        vals = [r.get(n) for r in items if isinstance(r.get(n), str)]
        if not vals:
            continue
        if f.type == "string" and sum(v.endswith(("...", "\u2026")) for v in vals) > 0.2 * len(vals):
            problems.append(f"{n} looks truncated (ends with ...): read a full value, e.g. a title attribute")
        if f.type == "string" and sum(v.startswith(("/", "http")) for v in vals) > 0.5 * len(vals):
            problems.append(f"{n} holds links, not text: use attr text")
        if f.type == "url" and sum(not v.startswith(("/", "http", "?")) and "." not in v for v in vals) > 0.5 * len(vals):
            problems.append(f"{n} is not a link: use attr href")
    # Schema invariants, e.g. "sale_price < price".
    for rule in schema.rules:
        a, op, b = rule.split()
        pairs = [(r.get(a), r.get(b)) for r in items if isinstance(r.get(a), (int, float)) and isinstance(r.get(b), (int, float))]
        broken = sum(1 for x, y in pairs if not (x < y if op == "<" else x <= y))
        if pairs and broken:
            problems.append(f"{a} breaks '{rule}' on {broken} of {len(pairs)} items: the two selectors may be swapped")
    # Numbers that are mostly zero usually mean the regex captured the wrong part.
    for f in schema.fields:
        if f.type in ("integer", "number"):
            vals = [r.get(f.name) for r in items if isinstance(r.get(f.name), (int, float))]
            if vals and sum(v == 0 for v in vals) > 0.5 * len(vals):
                problems.append(f"{f.name} is 0 on most items: the regex probably captured the wrong part")
    # Duplicates usually mean the item selector matched a wrapper and a child.
    keys = [tuple(sorted((k, str(v)) for k, v in r.items())) for r in items]
    if items and len(set(keys)) < 0.9 * len(keys):
        problems.append(f"{len(keys) - len(set(keys))} duplicate items: item_selector may match nested elements")
    return Report(
        pages=len(pages),
        items=len(items),
        fill={k: round(v, 3) for k, v in fill.items()},
        problems=problems,
    )
