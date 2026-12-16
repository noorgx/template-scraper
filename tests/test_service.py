"""Onboard, run, drift, repair on Postgres against the live test web (Python runner; the Rust runner
is covered by test_parity.py)."""

import os

import httpx
import psycopg
import pytest
from conftest import ScriptedLLM, ref

from template_scraper.db import make_pool
from template_scraper.service import Service
from template_scraper.worker import handle

DSN = os.environ.get("TEST_DATABASE_URL", "postgresql://ts:ts_local_only@127.0.0.1:54470/ts_test")


@pytest.fixture()
def svc(monkeypatch):
    admin = DSN.rsplit("/", 1)[0] + "/postgres"
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute("drop database if exists ts_test with (force)")
        c.execute("create database ts_test")
    pool = make_pool(DSN)
    # Sampling uses plain HTTP here; the browser path is exercised in the eval.
    monkeypatch.setattr(
        "template_scraper.service.sample",
        lambda urls: __import__("template_scraper.sampler", fromlist=["Samples"]).Samples(
            pages=__import__("template_scraper.sampler", fromlist=["fetch_http"]).fetch_http(urls),
            render="http",
        ),
    )
    yield lambda llm: Service(pool, llm)
    pool.close()


def test_onboard_run_drift_repair(svc, testweb):
    httpx.post(f"{testweb}/_admin/reset")
    s = svc(ScriptedLLM(ref("bookshelf-v1")))
    urls = [f"{testweb}/bookshelf/page-{n}.html" for n in (1, 2)]
    out = s.onboard("bookshelf", "books", urls[0], urls)
    assert out["ok"] and out["version"] == 1

    pages = s.crawl_urls("bookshelf")
    assert len(pages) == 25
    run1 = s.run("bookshelf", pages, runner="python")
    assert run1["items"] == 500 and run1["drift"] == []

    httpx.post(f"{testweb}/_admin/layout", json={"site": "bookshelf", "layout": "v2"})
    run2 = s.run("bookshelf", pages, runner="python")
    assert run2["drift"] and run2["items"] == 0
    s.run("bookshelf", pages, runner="python")  # a second drifting run joins the open event

    s.llm = ScriptedLLM(ref("bookshelf-v2"))
    assert handle(s) is True
    assert handle(s) is False  # one event, repaired once
    assert s.active("bookshelf")["version"] == 2

    run3 = s.run("bookshelf", pages, runner="python")
    assert run3["items"] == 500 and run3["drift"] == [] and run3["template_version"] == 2
    with s.pool.connection() as c:
        assert c.execute("select count(*), max(status) from drift_events").fetchone() == (1, "repaired")
        assert c.execute("select string_agg(status, ',' order by version) from templates").fetchone()[0] == "retired,active"
    httpx.post(f"{testweb}/_admin/reset")


def test_running_a_site_without_an_active_template_is_a_409_not_a_500():
    from fastapi.testclient import TestClient

    from template_scraper.api import app

    with TestClient(app) as client:
        r = client.post("/api/sites/never-onboarded/runs", json={})
    assert r.status_code == 409, r.text
