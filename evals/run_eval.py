"""Template eval on the corpus (ground truth for every record).

1. generate: a template per site from 2 sample pages, scored on all 25 pages
2. drift: the old template on the redesigned layout must be flagged; repair from 2 new samples, scored on 25 pages
3. baseline: the model extracts pages directly (5 pages per layout), scored the same way

Usage: TS_LLM=record TS_THINK=1 uv run python evals/run_eval.py   (replay: TS_LLM=replay, no model needed)
Writes evals/results/eval.json.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from template_scraper import generate as gen
from template_scraper.baseline import llm_extract
from template_scraper.costs import PRICES, Usage
from template_scraper.extract import extract
from template_scraper.llm import OllamaLLM, ReplayLLM
from template_scraper.schemas import SCHEMAS, SITE_KIND
from template_scraper.validate import check

ROOT = Path(__file__).resolve().parent.parent
SITES = ROOT / "corpus/sites"
OUT = ROOT / "evals/results/eval.json"
REC = ROOT / "evals/recordings/templates.jsonl"
DRIFTED = ["bookshelf", "hireboard", "voltmart"]
BASELINE_PAGES = 5


def pages(site: str, layout: str) -> list[str]:
    if site == "homefinder":
        # Rendered DOM, as the browser sampler sees it; cached so replays need no browser.
        cache = ROOT / "evals/rendered" / site / layout
        if not cache.exists():
            from template_scraper.sampler import fetch_browser

            cache.mkdir(parents=True)
            urls = [(SITES / site / layout / f"page-{p}.html").resolve().as_uri() for p in range(1, 26)]
            for p, html in enumerate(fetch_browser(urls), 1):
                (cache / f"page-{p}.html").write_text(html, encoding="utf-8")
        return [(cache / f"page-{p}.html").read_text(encoding="utf-8") for p in range(1, 26)]
    return [(SITES / site / layout / f"page-{p}.html").read_text(encoding="utf-8") for p in range(1, 26)]


def score(got_pages: list[list[dict]], site: str, n: int | None = None) -> dict:
    truth = json.loads((SITES / site / "truth.json").read_text())
    exact = fields_ok = fields_total = items = 0
    per_field: dict[str, list[int]] = {}
    for i, got in enumerate(got_pages[:n] if n else got_pages, 1):
        want = truth[f"page-{i}.html"]
        items += len(want)
        for j, w in enumerate(want):
            g = got[j] if j < len(got) else {}
            exact += g == w
            for k, v in w.items():
                ok = g.get(k) == v or (isinstance(v, float) and isinstance(g.get(k), (int, float)) and abs(g[k] - v) < 0.005)
                fields_ok += ok
                fields_total += 1
                per_field.setdefault(k, [0, 0])
                per_field[k][0] += ok
                per_field[k][1] += 1
    return {
        "items": items,
        "record_exact": round(exact / items, 4),
        "field_accuracy": round(fields_ok / fields_total, 4),
        "weak_fields": {k: round(a / b, 3) for k, (a, b) in per_field.items() if a < b},
    }


def tokens(usage: list[Usage]) -> dict:
    return {
        "calls": len(usage),
        "input": sum(u.input_tokens for u in usage),
        "output": sum(u.output_tokens for u in usage),
        "seconds": round(sum(u.seconds for u in usage), 1),
    }


def main() -> None:
    mode = os.environ.get("TS_LLM", "replay")
    inner = OllamaLLM(think=os.environ.get("TS_THINK", "1") == "1")
    llm = ReplayLLM(REC, mode, inner if mode == "record" else None, model=inner.model, think=inner.think)
    out: dict = {
        "model": inner.model,
        "prompt_version": gen.PROMPT_VERSION,
        "generate": {},
        "drift": {},
        "baseline": {},
    }

    for site, kind in SITE_KIND.items():
        schema = SCHEMAS[kind]
        p = pages(site, "v1")
        t0 = time.time()
        res = gen.generate(llm, schema, p[:2])
        got = [extract(h, res.template) for h in p] if res.template else [[] for _ in p]
        out["generate"][site] = {
            "ok": res.ok,
            "attempts": len(res.attempts),
            "errors": res.errors,
            # What the checks still reported on the last attempt (empty when it passed).
            "last_problems": res.attempts[-1].report.problems if res.attempts and not res.ok else [],
            **tokens(res.usage),
            **score(got, site),
            "wall_s": round(time.time() - t0, 1),
            "template": res.template.model_dump(exclude_none=True) if res.template else None,
        }
        print(
            site,
            "generate",
            out["generate"][site]["ok"],
            out["generate"][site]["record_exact"],
            flush=True,
        )

        if site in DRIFTED and res.template:
            p2 = pages(site, "v2")
            old_on_new = [extract(h, res.template) for h in p2]
            report = check(old_on_new[:2], res.template, schema)
            rep = gen.repair(llm, schema, res.template, p2[:2], report.problems) if report.problems else None
            got2 = [extract(h, rep.template) for h in p2] if rep and rep.template else old_on_new
            out["drift"][site] = {
                "detected": bool(report.problems),
                "problems": report.problems,
                "old_template_on_new": score(old_on_new, site),
                "repaired": bool(rep and rep.ok),
                "attempts": len(rep.attempts) if rep else 0,
                "errors": rep.errors if rep else [],
                "last_problems": rep.attempts[-1].report.problems if rep and rep.attempts and not rep.ok else [],
                **tokens(rep.usage if rep else []),
                **score(got2, site),
            }
            print(
                site,
                "drift",
                out["drift"][site]["detected"],
                out["drift"][site]["repaired"],
                out["drift"][site]["record_exact"],
                flush=True,
            )

        # Baseline: the model reads each page (no thinking: a per-page extractor would not pay for it).
        base_llm = ReplayLLM(
            REC,
            mode,
            OllamaLLM(think=False) if mode == "record" else None,
            model=inner.model,
            think=False,
        )
        recs, usage = [], []
        for h in p[:BASELINE_PAGES]:
            try:
                r, u = llm_extract(base_llm, schema, h)
            except Exception as e:  # noqa: BLE001 - a failed page scores as empty
                print(site, "baseline page failed:", str(e)[:120])
                r, u = [], Usage(inner.model, "baseline", 0, 0)
            recs.append(r)
            usage.append(u)
        out["baseline"][site] = {**tokens(usage), **score(recs, site, BASELINE_PAGES)}
        print(site, "baseline", out["baseline"][site]["record_exact"], flush=True)

    out["cost"] = cost_table(out)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps(out["cost"], indent=1))


def cost_table(out: dict) -> dict:
    """Cost per 1,000 pages for a site crawled at 25,000 pages a month with one layout change a month."""
    gen_in = sum(v["input"] for v in out["generate"].values()) / len(out["generate"])
    gen_out = sum(v["output"] for v in out["generate"].values()) / len(out["generate"])
    rep = list(out["drift"].values()) or [{"input": 0, "output": 0}]
    rep_in = sum(v["input"] for v in rep) / len(rep)
    rep_out = sum(v["output"] for v in rep) / len(rep)
    base = list(out["baseline"].values())
    page_in = sum(v["input"] for v in base) / sum(BASELINE_PAGES for _ in base)
    page_out = sum(v["output"] for v in base) / sum(BASELINE_PAGES for _ in base)
    monthly_pages = 25_000
    table = {}
    for model, (pin, pout) in PRICES.items():
        template_usd = ((gen_in + rep_in) * pin + (gen_out + rep_out) * pout) / 1e6  # one generation + one repair a month
        table[model] = {
            "template_usd_per_1000_pages": round(template_usd / monthly_pages * 1000, 5),
            "llm_every_page_usd_per_1000_pages": round((page_in * pin + page_out * pout) / 1e6 * 1000, 3),
        }
    return {
        "assumptions": {
            "pages_per_site_month": monthly_pages,
            "generations": 1,
            "repairs": 1,
            "tokens_per_generation": [round(gen_in), round(gen_out)],
            "tokens_per_repair": [round(rep_in), round(rep_out)],
            "tokens_per_page_llm": [round(page_in), round(page_out)],
        },
        "by_model": table,
    }


if __name__ == "__main__":
    main()
