"""The test web: serves corpus/sites/<site>/<layout>/page-N.html as http://host/<site>/page-N.html.
POST /_admin/layout {"site": "bookshelf", "layout": "v2"} switches a site to its redesign (drift).
Run: uv run uvicorn template_scraper.testweb:app --port 8090
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2] / "corpus" / "sites"
app = FastAPI(title="test web")
layouts: dict[str, str] = {}
CSS = "body{font-family:sans-serif;max-width:1100px;margin:auto}.product_pod,.job-card,.product,.tile,.home,.recipe-card{border:1px solid #ddd;margin:6px;padding:8px}"


def current(site: str) -> str:
    return layouts.get(site, "v1")


class Switch(BaseModel):
    site: str
    layout: str


@app.post("/_admin/layout")
def switch(s: Switch):
    if not (ROOT / s.site / s.layout).is_dir():
        raise HTTPException(404, "no such site or layout")
    layouts[s.site] = s.layout
    return {"site": s.site, "layout": s.layout}


@app.post("/_admin/reset")
def reset():
    layouts.clear()
    return {"ok": True}


@app.get("/static/site.css", response_class=PlainTextResponse)
def css():
    return CSS


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/{site}/{page}", response_class=HTMLResponse)
def page(site: str, page: str):
    f = ROOT / site / current(site) / page
    if not f.is_file() or ".." in page:
        raise HTTPException(404)
    return f.read_text(encoding="utf-8")
