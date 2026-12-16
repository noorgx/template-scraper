# 0002. A template is stored only after it passes checks on the samples

Date: 2026-12-16. Status: accepted.

## Context
A 4B local model wrote templates that looked right but were not:
- rating returned as "star-rating Five"
- truncated titles
- names filled with URLs
- swapped prices
- salaries cut at the comma

## Decision
Every template runs on the samples before it is stored. Checks that need no labels:
- required fill of 98% or more
- no empty pages
- no duplicates
- value shape: truncated text, links in text fields
- schema invariants such as `sale_price < price` and `salary_min <= salary_max`
- numbers cut at a thousands separator (compared with the raw text)

Problems go back to the model with the raw values each failing rule read, for up to 4 attempts. Types and required flags come from the schema, not the model. If every attempt fails, the best rule per field is merged and checked once more.

## Consequences
- The same checks are the drift signal in production (fill rates per run).
- The reference templates pass every check with no false alarms; tests cover each check.
