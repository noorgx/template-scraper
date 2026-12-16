"""Template checks without labels: what the pipeline can know on a new site, and what drift
detection watches in production. Accuracy against ground truth lives in evals/score.py."""

from __future__ import annotations

import re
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
    # A lazy group at the very end of a regex ("by (.+?)") captures as little as it can: one character.
    for r in template.fields:
        if r.regex and re.search(r"[+*]\?\)\$?$", r.regex):
            problems.append(f"{r.name}: regex {r.regex!r} ends in a lazy group and captures one character; use (.+)")
    for n, f in by_name.items():
        nums = [r.get(n) for r in items if isinstance(r.get(n), (int, float)) and not isinstance(r.get(n), bool)]
        if nums and f.min is not None and sum(v < f.min for v in nums) > 0.2 * len(nums):
            problems.append(
                f"{n} is below {f.min:g} on {round(sum(v < f.min for v in nums) / len(nums) * 100)}% of items "
                f"(e.g. {min(nums):g}): a scaled value like 85k needs multiply"
            )
        if nums and f.max is not None and sum(v > f.max for v in nums) > 0.2 * len(nums):
            problems.append(f"{n} is above {f.max:g} on most items (e.g. {max(nums):g})")
    for n, f in by_name.items():
        vals = [r.get(n) for r in items if isinstance(r.get(n), str)]
        if not vals:
            continue
        if f.type == "string" and sum(len(v.strip()) <= 2 for v in vals) > 0.5 * len(vals):
            problems.append(f"{n} is only 1 or 2 characters on most items (e.g. {vals[0]!r}): the value is cut short")
        if f.type == "string" and sum(v.endswith(("...", "\u2026")) for v in vals) > 0.2 * len(vals):
            problems.append(f"{n} looks truncated (ends with ...): read a full value, e.g. a title attribute")
        if f.type == "string" and sum(v.startswith(("/", "http")) for v in vals) > 0.5 * len(vals):
            problems.append(f"{n} holds links, not text: use attr text")
        not_links = sum(" " in v or not (v.startswith(("/", "http", "?", "./", "../")) or "." in v) for v in vals)
        if f.type == "url" and not_links > 0.5 * len(vals):
            problems.append(f"{n} is not a link: use attr href")
        # A label left in every value ("Recipe by ...", "SKU ...", "by ..."): cut it with a regex.
        if f.type == "string" and len(vals) >= 5:
            first = [v.split(" ")[:2] for v in vals]
            for k in (2, 1):
                words = first[0][:k]
                prefix = " ".join(words)
                # A label ends in ":", a lowercase connector ("by", "from") or an all-caps code ("SKU");
                # a shared capitalized word ("The ...") is data.
                last = words[-1] if words else ""
                looks_like_label = last.endswith(":") or last.islower() or (last.isupper() and len(last) > 1)
                if looks_like_label and sum(v.startswith(prefix + " ") for v in vals) >= 0.9 * len(vals) and len(set(vals)) > 1:
                    problems.append(f"{n} values all start with {prefix!r}: cut the label with a regex")
                    break
    # A yes/no field with one value on every item usually means the true/false words were not set.
    for n, f in by_name.items():
        if f.type != "boolean":
            continue
        vals = [r.get(n) for r in items if isinstance(r.get(n), bool)]
        if len(vals) >= 10 and len(set(vals)) == 1:
            problems.append(f"{n} is {vals[0]} on all {len(vals)} items: set true_values to the words that mean true")
    # Schema invariants, e.g. "sale_price < price".
    for rule in schema.rules:
        a, op, b = rule.split()
        pairs = [(r.get(a), r.get(b)) for r in items if isinstance(r.get(a), (int, float)) and isinstance(r.get(b), (int, float))]
        broken = sum(1 for x, y in pairs if not (x < y if op == "<" else x <= y))
        if pairs and broken:
            problems.append(f"{a} breaks '{rule}' on {broken} of {len(pairs)} items: the two selectors may be swapped")
    # Two numeric fields read by the same rule get the same number ("4.0 stars (623 reviews)").
    numeric = {f.name for f in schema.fields if f.type in ("integer", "number")}
    seen_rules: dict[tuple, str] = {}
    for r in template.fields:
        if r.name in numeric:
            key = (r.selector, r.attr, r.regex)
            if key in seen_rules:
                problems.append(
                    f"{r.name} and {seen_rules[key]} read the same number from {r.selector!r}: use a regex to pick each one"
                )
            seen_rules.setdefault(key, r.name)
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
