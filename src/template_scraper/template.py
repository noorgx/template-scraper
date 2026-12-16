"""Extraction template: what the model writes once per site layout and the runners apply to
every page. Plain JSON, so the Rust runner reads the same file (runner/src/template.rs)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FieldType = Literal["string", "integer", "number", "boolean", "date", "url"]


class FieldRule(BaseModel):
    name: str = Field(description="Output field name from the target schema")
    selector: str = Field(description="CSS selector relative to the item element; empty string means the item element itself")
    # One attribute name only: a small model otherwise packs other keys into it ("text.regex ...").
    attr: str = Field(
        default="text",
        pattern=r"^[A-Za-z_][-A-Za-z0-9_:]*$",
        description='"text" for the element text, or ONE attribute name such as href, title, class, datetime, data-sku. '
        "Put regex, map and type in their own keys.",
    )
    regex: str | None = Field(
        default=None,
        description="Optional regex applied to the raw value; the first capture group that matched text is kept",
    )
    type: FieldType = "string"
    multiply: float | None = Field(
        default=None,
        description="Numbers only: multiply after parsing, e.g. 1000 for values written as 120k",
    )
    map: dict[str, str] | None = Field(
        default=None,
        description="Optional mapping: exact raw value, else the first key found as a whole word, e.g. {'Three': '3'}",
    )
    true_values: list[str] | None = Field(
        default=None,
        description="Booleans only: raw values that mean true (case-insensitive substring match)",
    )
    date_format: str | None = Field(
        default=None,
        description="Dates only: strptime format of the raw value, e.g. %d %b %Y; omit if already ISO",
    )
    required: bool = True


class Template(BaseModel):
    item_selector: str = Field(description="CSS selector matching one element per record on a listing page")
    fields: list[FieldRule]
    next_page_selector: str | None = Field(
        default=None,
        description="CSS selector of the link to the next page (its href is followed)",
    )
    render: Literal["http", "browser"] = Field(
        default="http",
        description="browser when items only appear after JavaScript runs",
    )


class TargetField(BaseModel):
    name: str
    type: FieldType
    description: str
    required: bool = True
    # Plausible range for numbers (a yearly salary is not 85): catches a missing "multiply".
    min: float | None = None
    max: float | None = None


class TargetSchema(BaseModel):
    name: str
    fields: list[TargetField]
    # Invariants that hold on every record, "a < b" / "a <= b" between two fields (skipped when either is empty).
    rules: list[str] = []
