"""Cost report: what templates cost to write (from the store) per page actually processed, next to
the eval's measured cost of a model reading every page (evals/results/eval.json)."""

from __future__ import annotations

import json
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

EVAL = Path(__file__).resolve().parents[2] / "evals/results/eval.json"


def cost_report(pool: ConnectionPool) -> dict:
    with pool.connection() as c, c.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            """select s.id as site, count(t.id) as template_versions,
                      coalesce(sum(t.input_tokens), 0) as input_tokens, coalesce(sum(t.output_tokens), 0) as output_tokens,
                      coalesce(sum(t.usd), 0)::float as template_usd,
                      (select coalesce(sum(pages), 0) from runs r where r.site_id = s.id) as pages
               from sites s left join templates t on t.site_id = s.id group by s.id order by s.id"""
        ).fetchall()
    for r in rows:
        r["template_usd_per_1000_pages"] = round(r["template_usd"] / r["pages"] * 1000, 6) if r["pages"] else None
    measured = json.loads(EVAL.read_text())["cost"] if EVAL.exists() else None
    return {"sites": rows, "eval": measured}
