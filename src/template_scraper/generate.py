"""Writes and repairs templates. The model sees reduced sample pages and the target schema, writes a
template, and the template is run on the samples at once. Problems found there (empty fields,
no items, duplicates) go back to the model for up to MAX_ATTEMPTS rounds. A template is stored
only when it passes. Repair is the same loop, starting from the old template and the new pages."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .costs import Usage
from .extract import convert, extract, raw_value
from .llm import LLM, LLMError
from .reduce import reduce_html
from .template import TargetSchema, Template
from .validate import Report, check

MAX_ATTEMPTS = 4
PROMPT_VERSION = "t1"

SYSTEM = """You write extraction templates for a web scraper. A template is CSS selectors plus small value rules.
A plain scraper applies your template to thousands of pages, so it must work on every page of this layout, not just the samples.
Rules:
- item_selector matches exactly one element per record on a listing page. Prefer stable class names over position.
- Each field selector is relative to the item element. Use "" to read an attribute of the item element itself.
- attr is "text" for the visible text, or an attribute name (href, title, class, datetime, data-...). Prefer an attribute when the text is truncated or decorated.
- regex keeps the first capture group that matched text; use it to cut labels like "by ", "SKU ", " in stock".
  Example: on "Rent: £950 to £1,100 a month", regex "£([\\d,]+) to" gives "950" and regex "to £([\\d,]+)" gives "1,100".
- map turns words into values: the exact raw value, or else the first key found as a whole word.
  Example: class "level-badge Gold" with map {"Bronze": "1", "Silver": "2", "Gold": "3"} gives "3".
- A comma selector "a, b" returns the first match in document order: use it for fallbacks.
- type number/integer strips currency, commas and spaces; multiply scales values written like 120k (multiply 1000).
- date_format is a Python strptime format for dates that are not ISO (e.g. "%d %b %Y"). Omit it for ISO dates.
- boolean fields use true_values: substrings of the raw value that mean true.
- Mark a field required=false only if the schema says it is optional.
- next_page_selector matches the link to the next page."""


@dataclass
class Attempt:
    template: Template
    report: Report
    usage: Usage


@dataclass
class Result:
    template: Template | None
    attempts: list[Attempt] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.template is not None

    @property
    def usage(self) -> list[Usage]:
        return [a.usage for a in self.attempts]


def _schema_text(schema: TargetSchema) -> str:
    return "\n".join(f"- {f.name} ({f.type}{'' if f.required else ', optional'}): {f.description}" for f in schema.fields)


def _samples_text(samples: list[str]) -> str:
    # Two reduced pages: enough to see the repeated structure and the variants.
    return "\n\n".join(f"Sample page {i + 1}:\n{reduce_html(h)}" for i, h in enumerate(samples[:2]))


def _raw_examples(template: Template, html: str, names: list[str]) -> str:
    # What each failing rule actually read, before conversion: the model can fix the regex from it.
    from selectolax.lexbor import LexborHTMLParser

    items = LexborHTMLParser(html).css(template.item_selector)[:2]
    lines = []
    for r in template.fields:
        if r.name in names:
            raws = [raw_value(i, r) for i in items]
            if all(v is None for v in raws):
                lines.append(
                    f"- {r.name}: selector {r.selector!r} matched NO element inside the item (or attr {r.attr!r} is missing). Pick a selector that exists in the item HTML."
                )
            else:
                lines.append(
                    f"- {r.name}: selector {r.selector!r} attr {r.attr!r} read {raws}; regex {r.regex!r} and type {r.type} turned that into {[convert(v, r) for v in raws]}"
                )
    return "\n".join(lines)


_THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+")


def _cut_numbers(template: Template, html: str, schema: TargetSchema) -> list[str]:
    """Numbers the regex cut at a thousands separator: raw "$95,000", parsed 95."""
    from selectolax.lexbor import LexborHTMLParser

    numeric = {f.name for f in schema.fields if f.type in ("integer", "number")}
    out = []
    for r in template.fields:
        if r.name not in numeric:
            continue
        for item in LexborHTMLParser(html).css(template.item_selector)[:5]:
            raw = raw_value(item, r) or ""
            parsed = convert(raw, r)
            for tok in _THOUSANDS.findall(raw):
                full = int(tok.replace(",", ""))
                if parsed is not None and parsed != full and str(full).startswith(str(int(parsed))) and parsed < full:
                    out.append(f"{r.name}: regex cut {tok!r} to {parsed}; include the commas in the capture group")
                    break
            else:
                continue
            break
    return out


def _cut_text(template: Template, html: str, schema: TargetSchema) -> list[str]:
    """Text the regex stopped too early: raw "by Gita Ferreira", captured "Gita"."""
    from selectolax.lexbor import LexborHTMLParser

    text = {f.name for f in schema.fields if f.type == "string"}
    out = []
    for r in template.fields:
        if r.name not in text or not r.regex:
            continue
        items = LexborHTMLParser(html).css(template.item_selector)[:8]
        cut, example = 0, None
        for item in items:
            raw = raw_value(item, r) or ""
            got = convert(raw, r)
            if not isinstance(got, str) or not got:
                continue
            at = raw.find(got)
            rest = raw[at + len(got) :] if at >= 0 else ""
            # The value goes on with more words right after the capture.
            if re.match(r"^ \w", rest):
                cut += 1
                example = example or (raw, got)
        if items and cut >= 0.8 * len(items):
            out.append(
                f"{r.name}: regex {r.regex!r} captured {example[1]!r} from {example[0]!r}: the value goes on; widen the group to the end"
            )
    return out


def bad_selectors(template: Template) -> list[str]:
    """Selectors the parser rejects: reported as problems instead of crashing the run."""
    from selectolax.lexbor import LexborHTMLParser

    probe = LexborHTMLParser("<html><body><div></div></body></html>")
    out = []
    for name, sel in [("item_selector", template.item_selector), ("next_page_selector", template.next_page_selector or "")] + [
        (r.name, r.selector) for r in template.fields
    ]:
        if not sel.strip():
            continue
        try:
            probe.css_first(sel)
        except Exception:  # noqa: BLE001 - selectolax raises its own error type
            out.append(f"{name}: {sel!r} is not valid CSS")
    return out


def _enforce(template: Template, schema: TargetSchema) -> Template:
    # Types and required flags come from the schema, not from the model.
    by_name = {f.name: f for f in schema.fields}
    for r in template.fields:
        if r.name in by_name:
            r.type = by_name[r.name].type
            r.required = by_name[r.name].required
    return template


def _feedback(attempt: Attempt, samples: list[str]) -> str:
    rows = extract(samples[0], attempt.template)[:3]
    failing = [p.split(" ")[0] for p in attempt.report.problems]
    raw = _raw_examples(attempt.template, samples[0], failing) if attempt.report.items else ""
    return (
        f"Your template:\n{attempt.template.model_dump_json(exclude_none=True)}\n\n"
        f"Running it on the samples gave these problems:\n- " + "\n- ".join(attempt.report.problems) + "\n\n"
        f"First records it extracted:\n{json.dumps(rows, ensure_ascii=True)}\n\n"
        + (f"Raw values the failing rules read (before regex and type conversion):\n{raw}\n\n" if raw else "")
        + "Write a corrected template."
    )


def _loop(llm: LLM, step: str, first_prompt: str, samples: list[str], schema: TargetSchema) -> Result:
    result = Result(template=None)
    thinking = getattr(llm, "think", None)
    prompt = first_prompt
    for n in range(MAX_ATTEMPTS):
        if hasattr(llm, "temperature"):
            llm.temperature = 0.0 if n == 0 else 0.6  # type: ignore[attr-defined]
        try:
            template, usage = llm.structured(step, SYSTEM, prompt, Template)
        except LLMError as e:
            # A timeout or malformed output is one failed attempt, not the end of the loop. A model
            # that thinks can think until the timeout: the next attempt answers without thinking.
            result.errors.append(str(e)[:300])
            if getattr(llm, "think", False):
                llm.think = False  # type: ignore[attr-defined]
            continue
        template = _enforce(template, schema)
        invalid = bad_selectors(template)
        if invalid:
            report = Report(pages=len(samples), items=0, fill={}, problems=invalid)
            attempt = Attempt(template, report, usage)
            result.attempts.append(attempt)
            prompt = (
                first_prompt
                + "\n\n"
                + f"Your template:\n{template.model_dump_json(exclude_none=True)}\n\nProblems:\n- "
                + "\n- ".join(invalid)
                + "\n\nWrite a corrected template."
            )
            continue
        pages = [extract(h, template) for h in samples]
        report = check(pages, template, schema)
        report.problems.extend(_cut_numbers(template, samples[0], schema))
        report.problems.extend(_cut_text(template, samples[0], schema))
        attempt = Attempt(template, report, usage)
        result.attempts.append(attempt)
        if attempt.report.ok:
            result.template = template
            if thinking is not None:
                llm.think = thinking  # type: ignore[attr-defined]
            return result
        prompt = first_prompt + "\n\n" + _feedback(attempt, samples)
    if thinking is not None:
        llm.think = thinking  # type: ignore[attr-defined]
    merged = _merge(result.attempts, samples, schema)
    if merged is not None:
        result.template = merged
    return result


def _field_problems(report: Report, name: str) -> bool:
    return any(p.startswith(name + " ") or p.startswith(name + ":") for p in report.problems)


def _merge(attempts: list[Attempt], samples: list[str], schema: TargetSchema) -> Template | None:
    """Every attempt failed: take, per field, the rule from the attempt where that field had no problem
    and the highest fill, among attempts that share the most common item selector. Validate the result."""
    if not attempts:
        return None
    selectors = [a.template.item_selector for a in attempts if a.report.items]
    if not selectors:
        return None
    item_selector = max(set(selectors), key=selectors.count)
    pool = [a for a in attempts if a.template.item_selector == item_selector]
    rules = []
    for f in schema.fields:
        cands = [
            (a.report.fill.get(f.name, 0), -i, r)
            for i, a in enumerate(pool)
            for r in a.template.fields
            if r.name == f.name and not _field_problems(a.report, f.name)
        ]
        if not cands:
            return None
        rules.append(max(cands, key=lambda c: (c[0], c[1]))[2])
    base = pool[-1].template
    t = Template(
        item_selector=item_selector,
        fields=rules,
        next_page_selector=base.next_page_selector,
        render=base.render,
    )
    report = check([extract(h, t) for h in samples], t, schema)
    report.problems.extend(_cut_numbers(t, samples[0], schema))
    report.problems.extend(_cut_text(t, samples[0], schema))
    return t if report.ok else None


def generate(llm: LLM, schema: TargetSchema, samples: list[str]) -> Result:
    prompt = f"Target schema ({schema.name}):\n{_schema_text(schema)}\n\n{_samples_text(samples)}\n\nWrite the template."
    return _loop(llm, "generate", prompt, samples, schema)


def repair(
    llm: LLM,
    schema: TargetSchema,
    old: Template,
    samples: list[str],
    problems: list[str],
) -> Result:
    prompt = (
        f"The site changed its layout and this template stopped working.\nOld template:\n{old.model_dump_json(exclude_none=True)}\n\n"
        f"Problems on the new pages:\n- "
        + "\n- ".join(problems)
        + f"\n\nTarget schema ({schema.name}):\n{_schema_text(schema)}\n\n"
        f"{_samples_text(samples)}\n\nWrite a template for the new layout."
    )
    return _loop(llm, "repair", prompt, samples, schema)
