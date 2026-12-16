"""Pipeline: onboard a site (sample, generate, validate, store), run it with the cheap runner,
detect drift from fill rates, and repair the template with the model only when drift is found."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import generate as gen
from .costs import Usage
from .extract import extract, next_page
from .llm import LLM
from .sampler import fetch_browser, fetch_http, sample
from .schemas import SCHEMAS
from .template import Template

RUNNER_BIN = os.environ.get(
    "RUNNER_BIN",
    str(Path(__file__).resolve().parents[2] / "runner/target/release/template-runner"),
)
DRIFT_MIN_FILL = 0.9  # a required field below this share of items means the template broke
DRIFT_MAX_EMPTY_PAGES = 0.1


class NotFound(LookupError):
    pass


@dataclass
class RunStats:
    pages: int
    items: int
    empty_pages: int
    errors: int
    fill: dict[str, float]
    seconds: float
    records_path: str


def _usage_totals(usage: list[Usage]) -> tuple[int, int, float]:
    return (
        sum(u.input_tokens for u in usage),
        sum(u.output_tokens for u in usage),
        sum(u.usd for u in usage),
    )


class Service:
    def __init__(self, pool: ConnectionPool, llm: LLM, data_dir: str | None = None):
        self.pool, self.llm = pool, llm
        self.data_dir = Path(data_dir or os.environ.get("DATA_DIR", tempfile.gettempdir())) / "template-scraper-runs"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # ---------- reads ----------
    def site(self, site_id: str) -> dict:
        with self.pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
            row = cur.execute("select * from sites where id = %s", (site_id,)).fetchone()
        if not row:
            raise NotFound(site_id)
        return row

    def active(self, site_id: str) -> dict | None:
        with self.pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "select * from templates where site_id = %s and status = 'active'",
                (site_id,),
            ).fetchone()

    # ---------- onboarding ----------
    def onboard(self, site_id: str, kind: str, start_url: str, sample_urls: list[str]) -> dict:
        schema = SCHEMAS[kind]
        s = sample(sample_urls)
        with self.pool.connection() as c:
            c.execute(
                "insert into sites (id, kind, start_url, sample_urls, render) values (%s, %s, %s, %s, %s) "
                "on conflict (id) do update set kind = excluded.kind, start_url = excluded.start_url, sample_urls = excluded.sample_urls, render = excluded.render",
                (site_id, kind, start_url, Jsonb(sample_urls), s.render),
            )
        res = gen.generate(self.llm, schema, s.pages)
        if res.template:
            res.template.render = s.render  # type: ignore[assignment]
        return self._store(site_id, res, "generate")

    def _store(self, site_id: str, res: gen.Result, source: str) -> dict:
        tin, tout, usd = _usage_totals(res.usage)
        last = res.attempts[-1] if res.attempts else None
        validation = {
            "ok": res.ok,
            "problems": last.report.problems if last and not res.ok else [],
            "fill": last.report.fill if last else {},
        }
        template = res.template or (last.template if last else None)
        with self.pool.connection() as c:
            with c.transaction():
                (version,) = c.execute(
                    "select coalesce(max(version), 0) + 1 from templates where site_id = %s",
                    (site_id,),
                ).fetchone()  # type: ignore[misc]
                if res.ok:
                    c.execute(
                        "update templates set status = 'retired' where site_id = %s and status = 'active'",
                        (site_id,),
                    )
                c.execute(
                    "insert into templates (site_id, version, template, status, source, prompt_version, model, attempts, input_tokens, output_tokens, usd, validation) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        site_id,
                        version,
                        Jsonb(template.model_dump(exclude_none=True) if template else {}),
                        "active" if res.ok else "rejected",
                        source,
                        gen.PROMPT_VERSION,
                        self.llm.model,
                        len(res.attempts),
                        tin,
                        tout,
                        usd,
                        Jsonb(validation),
                    ),
                )
        return {
            "site_id": site_id,
            "version": version,
            "ok": res.ok,
            "attempts": len(res.attempts),
            "input_tokens": tin,
            "output_tokens": tout,
            "usd": usd,
            **validation,
        }

    # ---------- runs ----------
    def _run_python(self, template: Template, urls: list[str]) -> RunStats:
        started = time.perf_counter()
        pages = fetch_browser(urls) if template.render == "browser" else fetch_http(urls)
        out = self.data_dir / f"py-{int(time.time() * 1000)}.jsonl"
        records: list[dict[str, Any]] = []
        empty = 0
        with out.open("w", encoding="utf-8") as f:
            for u, html in zip(urls, pages, strict=True):
                rows = extract(html, template)
                empty += not rows
                for r in rows:
                    f.write(json.dumps({**r, "_source": u}) + "\n")
                records += rows
        names = [r.name for r in template.fields]
        fill = {n: (sum(1 for r in records if r.get(n) not in (None, "")) / len(records) if records else 0.0) for n in names}
        return RunStats(
            len(urls),
            len(records),
            empty,
            0,
            fill,
            time.perf_counter() - started,
            str(out),
        )

    def _run_rust(self, template: Template, urls: list[str], concurrency: int = 32) -> RunStats:
        with tempfile.TemporaryDirectory() as d:
            tpl = Path(d) / "t.json"
            tpl.write_text(template.model_dump_json(exclude_none=True), encoding="utf-8")
            lst = Path(d) / "urls.txt"
            lst.write_text("\n".join(urls), encoding="utf-8")
            out = self.data_dir / f"rs-{int(time.time() * 1000)}.jsonl"
            p = subprocess.run(
                [
                    RUNNER_BIN,
                    "--template",
                    str(tpl),
                    "--out",
                    str(out),
                    "urls",
                    "--urls-file",
                    str(lst),
                    "--concurrency",
                    str(concurrency),
                ],
                capture_output=True,
                text=True,
                timeout=3600,
            )
            if p.returncode != 0:
                raise RuntimeError(f"runner failed: {p.stderr.strip()[:500]}")
            s = json.loads(p.stdout.strip().splitlines()[-1])
        return RunStats(
            s["pages"],
            s["items"],
            s["empty_pages"],
            len(s["errors"]),
            s["fill"],
            s["seconds"],
            str(out),
        )

    def run(self, site_id: str, urls: list[str], runner: str = "rust") -> dict:
        site = self.site(site_id)
        row = self.active(site_id)
        if not row:
            raise NotFound(f"{site_id} has no active template")
        template = Template.model_validate(row["template"])
        if template.render == "browser":
            runner = "python"  # the Rust runner has no browser
        stats = self._run_rust(template, urls) if runner == "rust" else self._run_python(template, urls)
        problems = self.drift_problems(site["kind"], stats)
        with self.pool.connection() as c:
            with c.transaction():
                (run_id,) = c.execute(
                    "insert into runs (site_id, template_version, runner, pages, items, empty_pages, errors, fill, seconds, drift) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
                    (
                        site_id,
                        row["version"],
                        runner,
                        stats.pages,
                        stats.items,
                        stats.empty_pages,
                        stats.errors,
                        Jsonb(stats.fill),
                        stats.seconds,
                        bool(problems),
                    ),
                ).fetchone()  # type: ignore[misc]
                if problems:
                    c.execute(
                        "insert into drift_events (site_id, run_id, template_version, problems) values (%s, %s, %s, %s) "
                        "on conflict (site_id) where status in ('open', 'repairing') do nothing",
                        (site_id, run_id, row["version"], Jsonb(problems)),
                    )
        return {
            "run_id": run_id,
            "template_version": row["version"],
            "runner": runner,
            "drift": problems,
            **stats.__dict__,
        }

    @staticmethod
    def drift_problems(kind: str, stats: RunStats) -> list[str]:
        problems = []
        if stats.pages and stats.empty_pages / stats.pages > DRIFT_MAX_EMPTY_PAGES:
            problems.append(f"item_selector matched nothing on {stats.empty_pages} of {stats.pages} pages")
        for f in SCHEMAS[kind].fields:
            if f.required and stats.fill.get(f.name, 0) < DRIFT_MIN_FILL:
                problems.append(f"{f.name} is empty on {round((1 - stats.fill.get(f.name, 0)) * 100)}% of items")
        return problems

    # ---------- repair ----------
    def claim_drift(self) -> dict | None:
        with self.pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
            with c.transaction():
                return cur.execute(
                    "update drift_events set status = 'repairing', attempts = attempts + 1, locked_until = now() + interval '15 minutes', updated_at = now() "
                    "where id = (select id from drift_events where status = 'open' or (status = 'repairing' and locked_until < now()) "
                    "order by created_at limit 1 for update skip locked) returning *"
                ).fetchone()

    def repair(self, event: dict) -> dict:
        site = self.site(event["site_id"])
        row = self.active(site["id"])
        assert row is not None
        old = Template.model_validate(row["template"])
        urls = site["sample_urls"]
        pages = fetch_browser(urls) if site["render"] == "browser" else fetch_http(urls)
        res = gen.repair(self.llm, SCHEMAS[site["kind"]], old, pages, event["problems"])
        if res.template:
            res.template.render = site["render"]
        stored = self._store(site["id"], res, "repair")
        with self.pool.connection() as c:
            c.execute(
                "update drift_events set status = %s, repaired_version = %s, updated_at = now() where id = %s",
                (
                    "repaired" if stored["ok"] else ("failed" if event["attempts"] >= 3 else "open"),
                    stored["version"] if stored["ok"] else None,
                    event["id"],
                ),
            )
        return stored

    def crawl_urls(self, site_id: str, max_pages: int = 1000) -> list[str]:
        """Follows next links with the active template (HTTP) to list a site's pages."""
        site = self.site(site_id)
        row = self.active(site_id)
        assert row is not None
        t = Template.model_validate(row["template"])
        urls, url = [], site["start_url"]
        import httpx

        with httpx.Client(timeout=15) as c:
            while url and len(urls) < max_pages:
                urls.append(url)
                html = c.get(url).text
                nxt = next_page(html, t)
                url = str(httpx.URL(url).join(nxt)) if nxt else None
        return urls
