# 0001. The model writes a template per layout, not records per page

Date: 2026-12-16. Status: accepted.

## Context
A model on every page costs tokens on every page, forever, and is slow (seconds per page). Most sites have a handful of layouts that change a few times a year.

## Decision
The model sees 2 reduced sample pages and writes a template: CSS selectors plus small value rules (regex, map, multiply, date format, boolean words). The template runs on every page without a model. The model is called again only when drift is detected.

## Consequences
- Cost is per layout change, not per page. The measured comparison is in the README and `evals/results/eval.json`.
- A template cannot read meaning: "is this product on sale" must be expressible as selectors. Schema invariants (`sale_price < price`) catch the cases where it is not.
