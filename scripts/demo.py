"""Drives the running stack (docker compose up) through the API: onboard the 6 test sites with the
model, crawl each with the runner, redesign 3 sites, crawl again (drift), wait for the worker's
repairs, crawl once more. Usage: uv run python scripts/demo.py [--api http://localhost:8010]"""

import json
import sys
import time

import httpx

API = sys.argv[sys.argv.index("--api") + 1] if "--api" in sys.argv else "http://localhost:8010"
WEB = "http://testweb:8090"  # as the api container sees the test web
HOST_WEB = "http://localhost:8090"
SITES = {
    "bookshelf": "books",
    "hireboard": "jobs",
    "homefinder": "realty",
    "voltmart": "gadgets",
    "gigguide": "events",
    "pantry": "recipes",
}
REDESIGN = ["bookshelf", "hireboard", "voltmart"]
c = httpx.Client(base_url=API, timeout=1800)


def say(*a):
    print(*a, flush=True)


httpx.post(f"{HOST_WEB}/_admin/reset")
for site, kind in SITES.items():
    urls = [f"{WEB}/{site}/page-{n}.html" for n in (1, 2)]
    r = c.post("/api/sites", json={"id": site, "kind": kind, "start_url": urls[0], "sample_urls": urls}).json()
    say(site, "onboard", r.get("ok"), "v", r.get("version"), "attempts", r.get("attempts"), r.get("problems"))

active = {s["id"]: s.get("active_version") for s in c.get("/api/sites").json()}
onboarded = [s for s in SITES if active.get(s)]
for site in onboarded:
    r = c.post(f"/api/sites/{site}/runs", json={}).json()
    say(site, "run", r.get("runner"), r.get("pages"), r.get("items"), r.get("seconds"), "drift" if r.get("drift") else "ok")

REDESIGN = [s for s in REDESIGN if s in onboarded]
for site in REDESIGN:
    httpx.post(f"{HOST_WEB}/_admin/layout", json={"site": site, "layout": "v2"})
for site in REDESIGN:
    r = c.post(f"/api/sites/{site}/runs", json={}).json()
    say(site, "after redesign", r.get("items"), r.get("drift"))

# The worker repairs in the background; wait until no event is open (or 15 minutes).
deadline = time.time() + 900
while time.time() < deadline:
    open_events = [
        d for s in REDESIGN for d in c.get(f"/api/sites/{s}").json()["drift_events"] if d["status"] in ("open", "repairing")
    ]
    if not open_events:
        break
    time.sleep(10)
for site in REDESIGN:
    d = c.get(f"/api/sites/{site}").json()["drift_events"][0]
    say(site, "repair", d["status"], "v", d["repaired_version"])
    r = c.post(f"/api/sites/{site}/runs", json={}).json()
    say(site, "run after repair", r.get("template_version"), r.get("items"), "drift" if r.get("drift") else "ok")

say(json.dumps(c.get("/api/report").json()["sites"], indent=1))
