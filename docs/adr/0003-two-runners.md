# 0003. Two runners, one rule set: Rust for scale, Python for browser pages

Date: 2026-12-16. Status: accepted.

## Decision
- **Rust runner** (`runner/`): `scraper` + `fancy-regex` + tokio/reqwest. It fetches URLs concurrently with retries and backoff, and writes JSONL records plus fill-rate stats. It is the default for HTTP sites.
- **Python runner** (selectolax / lexbor). It handles sites that need a browser (Playwright), and serves as the reference implementation.
- Both implement the same rules:
  - text nodes joined with a space
  - comma selectors in document order
  - regex: first capture group with text
  - map: exact key, else whole word
  - numbers rounded half to even

## Evidence
- `tests/test_parity.py`: Rust records equal Python records equal ground truth on 4,000 items (8 layouts).
- Parse throughput on 10,000 pages, one thread: Rust 9,842 pages/s, Python 2,771 pages/s.
