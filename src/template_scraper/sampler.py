"""Fetches sample pages. Plain HTTP first; if the page's items only appear after JavaScript runs
(the rendered DOM has far more content than the raw HTML), the site is marked render=browser and
sampled with Playwright. Most sites stay on HTTP, where the cheap runners work."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from .reduce import reduce_html

JS_RATIO = 2.0  # rendered page this much larger than raw HTML (after reduction) means JavaScript builds it


@dataclass
class Samples:
    pages: list[str]
    render: str  # "http" | "browser"


def fetch_http(urls: list[str], timeout: float = 15.0) -> list[str]:
    with httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"user-agent": "template-scraper/0.1"},
    ) as c:
        out = []
        for u in urls:
            r = c.get(u)
            r.raise_for_status()
            out.append(r.text)
        return out


def fetch_browser(urls: list[str]) -> list[str]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        out = []
        for u in urls:
            page.goto(u, wait_until="networkidle")
            out.append(page.content())
        browser.close()
        return out


def sample(urls: list[str]) -> Samples:
    raw = fetch_http(urls)
    rendered = fetch_browser(urls[:1])[0]
    if len(reduce_html(rendered)) > JS_RATIO * len(reduce_html(raw[0])):
        return Samples(pages=fetch_browser(urls), render="browser")
    return Samples(pages=raw, render="http")
