"""The approach templates replace: send every page to the model and ask for the records.
Used only to measure accuracy and tokens for the comparison in evals/run_eval.py."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, create_model

from .costs import Usage
from .llm import LLM
from .reduce import reduce_html
from .template import TargetSchema

PY = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "date": str,
    "url": str,
}


def records_model(schema: TargetSchema) -> type[BaseModel]:
    item = create_model("Item", **{f.name: (PY[f.type] | None, None) for f in schema.fields})  # type: ignore[call-overload]
    return create_model("Page", records=(list[item], ...))  # type: ignore[valid-type]


SYSTEM = (
    "Extract every record on this listing page into the schema. One record per listed item, in page order. "
    "Numbers without currency or thousands separators; dates as YYYY-MM-DD; urls exactly as in href; null when absent."
)


def llm_extract(llm: LLM, schema: TargetSchema, html: str) -> tuple[list[dict[str, Any]], Usage]:
    # Full page: no collapsing of similar items (every record must be visible), scripts and styles removed.
    import template_scraper.reduce as r

    keep, r.KEEP_SIMILAR = r.KEEP_SIMILAR, 10_000
    try:
        page = reduce_html(html, max_chars=60_000)
    finally:
        r.KEEP_SIMILAR = keep
    fields = "\n".join(f"- {f.name} ({f.type}): {f.description}" for f in schema.fields)
    out, usage = llm.structured("baseline", SYSTEM, f"Schema:\n{fields}\n\nPage:\n{page}", records_model(schema))
    return [x.model_dump() for x in out.records], usage  # type: ignore[attr-defined]
