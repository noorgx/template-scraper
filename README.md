# Template Scraper: the model writes the recipe once per layout, a cheap runner does the pages

Showcase project (not client work). Scraping with a model on every page costs tokens on every page, forever. This system calls the model once per site layout.

- **Template:** the model studies 2 sample pages and writes an extraction template: CSS selectors plus small value rules.
- **Check:** the template is checked on the samples before it is stored.
- **Run:** a Rust (or Python) runner applies it to every page at no model cost.
- **Repair:** when a site changes its layout, fill rates drop; the run is flagged and the model repairs the template from the old version and fresh pages.

![Site detail](docs/screenshots/03-site-repaired.png)

## Results

Measured with **qwen3.5:4b** (a 4-billion-parameter local model, thinking on) on 6 test sites, 25 pages each, 500 records per site. Truth comes from the generator. Raw output: `evals/results/eval.json`; every model call is recorded in `evals/recordings.jsonl`, so `TS_LLM=replay` reproduces the run without a GPU.

**Template generation** (2 sample pages in, template out, then run on all 25 pages)

| Site | Layout | Attempts | Records exact |
|---|---|---|---|
| hireboard | jobs; salary "120k to 150k" | 2 | **100%** |
| homefinder | real estate; JavaScript-rendered, sampled with Playwright | 2 | **100%** |
| voltmart | gadgets; sale price next to the list price | 1 | **100%** |
| gigguide | events; dates as "Sat 14 Mar 2026" | 3 | **100%** |
| pantry | recipes; "by" labels, "4.5 stars (210)" | 4 | **100%** |
| bookshelf | books; truncated titles, star ratings as CSS classes | 4 | failed the checks after 4 attempts: **flagged, not stored** |

**Every template that passed the checks was 100% exact.** The checks caught each wrong template the model produced, so it was sent back with the raw values, not stored (see What testing found).

**Layout change and repair** (3 sites redesigned; the old template is run on the new layout)

| Site | Drift flagged | Repair |
|---|---|---|
| voltmart | yes (0 items) | 1 attempt, **100% exact** |
| hireboard | yes | failed after 3 attempts: the event stays open and alerts |
| bookshelf | (no template to break, see above) | |

**Cost per 1,000 pages** (25,000 pages per site per month; one generation and one repair, token counts measured on the local model, priced at Claude list prices)

| Model | Template approach | Model reads every page | Ratio |
|---|---|---|---|
| Claude Opus 5.5 | **$0.0096** | $42.07 | ~4,400x |
| Claude Sonnet 5.5 | $0.0048 | $21.04 | |
| Claude Haiku 5.5 | $0.00024 | $1.05 | |

The baseline, where the same model extracts from every page directly, was exact on 5 of 6 sites (voltmart 62%: it mixed up sale and list price). It takes 100 to 220 s per 5 pages locally, against milliseconds for the runner.

**Runners**

| What | Number |
|---|---|
| Rust = Python = ground truth | 4,000 of 4,000 records identical (8 layouts, 25 pages each; `tests/test_parity.py`) |
| Parse throughput, one thread, 10,000 pages | Rust **9,842 pages/s**, Python (selectolax) 2,771 pages/s |
| HTTP crawl, 3,000 pages from the test web (Docker network) | Rust **2,099 pages/s** at concurrency 32, 0 errors; Python 770 pages/s (sequential) |
| Tests | 32 pytest: extraction rules, every check, the retry and merge loop, onboard, run, drift, repair on Postgres with the live test web, Rust parity |

## What testing found

While building, eight new checks came from real model mistakes:

1. A lazy regex capturing one letter
2. A salary missing its x1000
3. A name cut at the first space
4. A yes/no field stuck on one value
5. Invalid CSS
6. Keys packed into `attr`
7. Truncated text
8. A label left in the value

One site in six (bookshelf) and one repair in three failed with the 4B model. Both were flagged, not stored silently.

## How it works

**The template.** Plain JSON that both runners read (`src/template_scraper/template.py`, `runner/src/template.rs`):

```json
{"item_selector": "div.product", "next_page_selector": "a.next", "render": "http",
 "fields": [
  {"name": "price", "selector": "span.was, span.now", "type": "number"},
  {"name": "sale_price", "selector": "span.was + span.now", "type": "number", "required": false},
  {"name": "stock", "selector": ".stock", "regex": "(\\d+) in stock", "type": "integer"}]}
```

- A comma selector returns the first match in document order: on a sale item the crossed-out price, otherwise the only price.
- regex keeps the first capture group that matched text.
- map uses the exact key, or else the first key found as a whole word.
- multiply handles values written like "120k".
- date_format takes strptime formats, and booleans use true_values.

**Checks before a template is stored** (no labels needed; the same checks run on every crawl as the drift signal):

| Check | Catches (seen in real model output) |
|---|---|
| Required fields filled on 98% or more of items | wrong selector, regex that never matches |
| Type from the schema, not the model | rating returned as "star-rating Five" |
| Truncated text | titles read from the link text "The Iron Lantern 81..." instead of the title attribute |
| Links in text fields, text in link fields | product name filled with the URL |
| Schema invariants (`sale_price < price`, `salary_min <= salary_max`) | regular and sale price swapped |
| Numbers cut at a thousands separator | "$95,000" parsed as 95 |
| Zeros on most items, duplicates, empty pages | regex capturing the wrong part, item selector on a wrapper |

Problems go back to the model with the raw values each failing rule read. If every attempt fails, the best rule per field is merged and checked once more. The model thinks before writing (thinking on); that is affordable because it runs once per layout.

**Drift and repair.** Every run stores fill rates per field. A required field below 90%, or more than 10% empty pages, opens one drift event per site. The repair worker claims it (SKIP LOCKED, 15-minute lease), writes version n+1 from the old template, the problems and fresh pages, and activates it in one transaction. After 3 failures the event is marked failed and an alarm fires.

**JavaScript pages.** The sampler compares the raw HTML with the rendered DOM. When JavaScript builds the items, the site is marked `render=browser`, sampled with Playwright, and run by the Python runner with Chromium.

Stack: Claude (production) / qwen3.5:4b on Ollama (local) · Rust runner (scraper, reqwest, tokio, fancy-regex) · Python runner (selectolax) · Playwright for JavaScript pages · FastAPI · PostgreSQL 17 · React 19 + shadcn/ui · Terraform (AWS ECS, EventBridge, S3)

## Screenshots

<!-- gallery:screenshots:start -->
4 screenshots from local runs (showcase, not client data).

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/01-sites.png"><img src="docs/screenshots/01-sites.png" alt="Sites, active template version, pages run"></a><br><sub>Sites, active template version, pages run</sub></td><td width="50%" valign="top"><a href="docs/screenshots/02-site-browser.png"><img src="docs/screenshots/02-site-browser.png" alt="A site fetched with a headless browser"></a><br><sub>A site fetched with a headless browser</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/03-site-repaired.png"><img src="docs/screenshots/03-site-repaired.png" alt="Layout change caught, template v2 written, diff against v1"></a><br><sub>Layout change caught, template v2 written, diff against v1</sub></td><td width="50%" valign="top"><a href="docs/screenshots/04-eval.png"><img src="docs/screenshots/04-eval.png" alt="Accuracy per site and cost per 1,000 pages"></a><br><sub>Accuracy per site and cost per 1,000 pages</sub></td></tr>
</table>
<!-- gallery:screenshots:end -->

## Architecture

<!-- gallery:architecture:start -->
Nine draw.io diagrams; source in `docs/diagrams/architecture.drawio`. Click for full size.

<table>
<tr><td width="33%" valign="top"><a href="docs/diagrams/1-context.png"><img src="docs/diagrams/1-context.png" alt="1. System context"></a><br><sub>1. System context</sub></td><td width="33%" valign="top"><a href="docs/diagrams/2-containers.png"><img src="docs/diagrams/2-containers.png" alt="2. Containers"></a><br><sub>2. Containers</sub></td><td width="33%" valign="top"><a href="docs/diagrams/3-deployment.png"><img src="docs/diagrams/3-deployment.png" alt="3. Deployment (AWS)"></a><br><sub>3. Deployment (AWS)</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/4-data-flow.png"><img src="docs/diagrams/4-data-flow.png" alt="4. Data flow"></a><br><sub>4. Data flow</sub></td><td width="33%" valign="top"><a href="docs/diagrams/5-sequence.png"><img src="docs/diagrams/5-sequence.png" alt="5. Sequence: drift and repair"></a><br><sub>5. Sequence: drift and repair</sub></td><td width="33%" valign="top"><a href="docs/diagrams/6-use-cases.png"><img src="docs/diagrams/6-use-cases.png" alt="6. Use cases"></a><br><sub>6. Use cases</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/7-modules.png"><img src="docs/diagrams/7-modules.png" alt="7. Modules"></a><br><sub>7. Modules</sub></td><td width="33%" valign="top"><a href="docs/diagrams/8-data-model.png"><img src="docs/diagrams/8-data-model.png" alt="8. ERD"></a><br><sub>8. ERD</sub></td><td width="33%" valign="top"><a href="docs/diagrams/9-state-machines.png"><img src="docs/diagrams/9-state-machines.png" alt="9. State machines"></a><br><sub>9. State machines</sub></td></tr>
</table>
<!-- gallery:architecture:end -->

Diagram source is generated by `scripts/generate_diagrams.py`.

## Run it

Needs Docker; Python 3.12+ with uv and Node 24 for development; a GPU for the local model.

```bash
docker compose --profile llm up -d --build      # db :54470, test web :8090, api :8010, worker, dashboard :5190, Ollama :11437
docker compose exec ollama ollama pull qwen3.5:4b
uv run python scripts/demo.py                    # onboard 6 sites, crawl, redesign 3, watch drift and repair
```

Dashboard: http://localhost:5190.

```bash
uv sync && uv run pytest -q                      # unit + integration (Postgres :54470)
TS_LLM=replay uv run python evals/run_eval.py    # eval from recorded model calls (no GPU)
TS_LLM=record uv run python evals/run_eval.py    # re-run against the local model and record
uv run python scripts/generate_sites.py          # regenerate the test web
```

The test web (`corpus/sites`) has 6 invented sites:

- 25 listing pages each, 20 items per page, ground truth for every record
- 3 sites with a redesigned second layout (same data, new markup)
- 1 site rendered by JavaScript

`corpus/reference` holds hand-written templates for every layout, used by the parity and runner tests.

## Cloud version

`deploy/terraform` (`terraform validate` passes):

- ECS Fargate: API with the dashboard (x2) and the repair worker
- a nightly crawl task scheduled by EventBridge Scheduler
- RDS Postgres 17
- S3 for records: private, moves to Infrequent Access at 30 days, deleted at a year
- Secrets Manager
- a CloudWatch alarm on failed repairs

CI (`.github/workflows/ci.yml`):

- Rust build and clippy
- ruff and pytest, including Rust parity on every corpus page
- eval replay from recorded calls
- dashboard build
- images with Trivy
- Terraform validate

## Decisions

<!-- gallery:decisions:start -->
- [0001. The model writes a template per layout, not records per page](docs/adr/0001-template-not-per-page.md)
- [0002. A template is stored only after it passes checks on the samples](docs/adr/0002-validate-before-store.md)
- [0003. Two runners, one rule set: Rust for scale, Python for browser pages](docs/adr/0003-two-runners.md)
- [0004. Postgres as template store and repair queue](docs/adr/0004-store-and-repair-queue.md)
<!-- gallery:decisions:end -->

## Limits

- Measured with a 4B local model. Claude has not been run on the eval yet (needs a key and a spending yes); the recordings make that a one-command run.
- One site in six (bookshelf) and one repair in three failed with that model. Both were flagged, not stored silently, which is the behaviour that matters in production; a larger model or a human edit closes them.
- Test sites are generated. Real sites add anti-bot measures, consent banners and A/B layouts.
- No proxy rotation or CAPTCHA handling, on purpose.

### Todo (needs the owner)

- GitHub Actions billing: CI is committed but has not run.
- Claude API key and a spending yes, to run the eval on `claude-opus-5-5`.
- AWS account for the deploy.
