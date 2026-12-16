"""Scheduled crawl: every site with an active template, its pages listed by following next links,
run with the Rust runner (Python for browser sites). Drift found here queues a repair."""

from __future__ import annotations

import logging
import os

from psycopg.rows import dict_row

from .db import make_pool
from .llm import llm_from_env
from .service import Service

log = logging.getLogger("crawl")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    svc = Service(make_pool(), llm_from_env(dict(os.environ)))
    with svc.pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
        sites = cur.execute(
            "select s.id from sites s join templates t on t.site_id = s.id and t.status = 'active' order by s.id"
        ).fetchall()
    for s in sites:
        try:
            out = svc.run(s["id"], svc.crawl_urls(s["id"]))
            log.info("%s: %s pages, %s items, drift=%s", s["id"], out["pages"], out["items"], bool(out["drift"]))
        except Exception:
            log.exception("%s: crawl failed", s["id"])


if __name__ == "__main__":
    main()
