"""The Rust runner and the Python runner give the same records on every corpus page, and both match
the ground truth. Needs artifacts/rust/ from tests/parity_run.sh (CI builds the runner first)."""

import json
from pathlib import Path

import pytest

from template_scraper.extract import extract
from template_scraper.template import Template

ROOT = Path(__file__).resolve().parent.parent
REFS = sorted(p for p in (ROOT / "corpus/reference").glob("*.json") if not p.stem.startswith("homefinder"))
RUST = ROOT / "artifacts/rust"


def _python(ref: Path) -> list[dict]:
    site, layout = ref.stem.rsplit("-", 1)
    t = Template.model_validate_json(ref.read_text())
    out = []
    for p in sorted((ROOT / "corpus/sites" / site / layout).glob("page-*.html")):
        out += [{**r, "_source": p.name} for r in extract(p.read_text(encoding="utf-8"), t)]
    return out


@pytest.mark.skipif(not RUST.exists(), reason="run tests/parity_run.sh first")
@pytest.mark.parametrize("ref", REFS, ids=[r.stem for r in REFS])
def test_rust_equals_python_equals_truth(ref):
    site, _ = ref.stem.rsplit("-", 1)
    rust = [json.loads(line) for line in (RUST / f"{ref.stem}.jsonl").read_text(encoding="utf-8").splitlines()]
    for r in rust:
        r["_source"] = Path(r["_source"]).name
    key = lambda r: (r["_source"], r.get("url"))  # noqa: E731
    py = sorted(_python(ref), key=key)
    rust = sorted(rust, key=key)
    assert len(rust) == len(py) == 500
    assert rust == py
    truth = json.loads((ROOT / "corpus/sites" / site / "truth.json").read_text())
    expected = sorted(({**r, "_source": page} for page, rows in truth.items() for r in rows), key=key)
    assert py == expected
