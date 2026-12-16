"""HTTP API. Errors are RFC 9457 problem documents."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from .db import make_pool
from .llm import llm_from_env
from .schemas import SCHEMAS
from .service import NotFound, Service

RUNS = Counter("ts_runs_total", "Runs by runner and drift", ["runner", "drift"])
PAGES = Counter("ts_pages_total", "Pages processed by runner", ["runner"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = make_pool()
    app.state.svc = Service(pool, llm_from_env(dict(os.environ)))
    yield
    pool.close()


app = FastAPI(title="Template scraper", lifespan=lifespan)


def svc(request: Request) -> Service:
    return request.app.state.svc


def problem(status: int, title: str) -> JSONResponse:
    return JSONResponse(
        {"type": "about:blank", "title": title, "status": status},
        status_code=status,
        media_type="application/problem+json",
    )


@app.exception_handler(NotFound)
async def not_found(_: Request, e: NotFound):
    return problem(404, f"not found: {e}")


class Onboard(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    kind: str
    start_url: str
    sample_urls: list[str] = Field(min_length=2, max_length=5)


class RunIn(BaseModel):
    urls: list[str] | None = None
    max_pages: int = Field(default=1000, le=100_000)
    runner: str = Field(default="rust", pattern="^(rust|python)$")


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/schemas")
def schemas():
    return {k: v.model_dump() for k, v in SCHEMAS.items()}


@app.post("/api/sites", status_code=201)
def onboard(body: Onboard, request: Request):
    if body.kind not in SCHEMAS:
        return problem(422, f"unknown kind {body.kind}")
    return svc(request).onboard(body.id, body.kind, body.start_url, body.sample_urls)


@app.get("/api/sites")
def sites(request: Request):
    with svc(request).pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """select s.id, s.kind, s.render, s.start_url, t.version as active_version,
                      (select count(*) from templates x where x.site_id = s.id) as versions,
                      (select coalesce(sum(usd), 0) from templates x where x.site_id = s.id) as template_usd,
                      (select coalesce(sum(pages), 0) from runs r where r.site_id = s.id) as pages,
                      (select count(*) from drift_events d where d.site_id = s.id) as drift_events
               from sites s left join templates t on t.site_id = s.id and t.status = 'active' order by s.id"""
        ).fetchall()


@app.get("/api/sites/{site_id}")
def site(site_id: str, request: Request):
    s = svc(request)
    site = s.site(site_id)
    with s.pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
        templates = cur.execute(
            "select * from templates where site_id = %s order by version desc",
            (site_id,),
        ).fetchall()
        runs = cur.execute(
            "select * from runs where site_id = %s order by id desc limit 20",
            (site_id,),
        ).fetchall()
        drift = cur.execute(
            "select * from drift_events where site_id = %s order by id desc limit 20",
            (site_id,),
        ).fetchall()
    return {**site, "templates": templates, "runs": runs, "drift_events": drift}


@app.post("/api/sites/{site_id}/runs")
def run(site_id: str, body: RunIn, request: Request):
    s = svc(request)
    if s.active(site_id) is None:
        raise HTTPException(409, f"site {site_id!r} has no active template: onboarding has not passed the checks yet")
    urls = body.urls or s.crawl_urls(site_id, body.max_pages)
    out = s.run(site_id, urls, body.runner)
    RUNS.labels(out["runner"], str(bool(out["drift"])).lower()).inc()
    PAGES.labels(out["runner"]).inc(out["pages"])
    return out


@app.get("/api/eval")
def eval_results():
    from .report import EVAL

    if not EVAL.exists():
        return problem(404, "no eval results yet: run evals/run_eval.py")
    import json

    return json.loads(EVAL.read_text())


@app.get("/api/report")
def report(request: Request):
    """Cost per 1,000 pages: templates (model tokens per site and repair) vs a model on every page."""
    from .report import cost_report

    return cost_report(svc(request).pool)
