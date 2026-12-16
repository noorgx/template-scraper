"""Parse throughput of the two runners on the same pages and template (no network).
Python runs here; the Rust timing comes from the runner's own stats in Docker (see README).
Usage: uv run python scripts/bench_runners.py [repeats]"""

import json
import sys
import time
from pathlib import Path

from template_scraper.extract import extract
from template_scraper.template import Template

ROOT = Path(__file__).resolve().parent.parent
repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 50
t = Template.model_validate_json((ROOT / "corpus/reference/voltmart-v1.json").read_text())
pages = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "corpus/sites/voltmart/v1").glob("page-*.html"))]
started = time.perf_counter()
items = 0
for _ in range(repeats):
    for html in pages:
        items += len(extract(html, t))
secs = time.perf_counter() - started
print(
    json.dumps(
        {
            "runner": "python",
            "pages": repeats * len(pages),
            "items": items,
            "seconds": round(secs, 2),
            "pages_per_second": round(repeats * len(pages) / secs),
        }
    )
)
