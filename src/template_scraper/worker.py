"""Repair worker: claims open drift events (SKIP LOCKED, 15-minute lease), asks the model for a new
template version, validates it on fresh samples, and activates it. Run: python -m template_scraper.worker"""

from __future__ import annotations

import logging
import os
import signal
import time

from .db import make_pool
from .llm import llm_from_env
from .service import Service

log = logging.getLogger("worker")
stop = False


def handle(svc: Service) -> bool:
    event = svc.claim_drift()
    if not event:
        return False
    try:
        out = svc.repair(event)
        log.info(
            "drift %s on %s: %s",
            event["id"],
            event["site_id"],
            f"repaired v{out['version']}" if out["ok"] else "repair failed",
        )
    except Exception:
        log.exception("repair crashed; the lease expires and another worker retries")
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    svc = Service(make_pool(), llm_from_env(dict(os.environ)))
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("stop", True))
    while not stop:
        if not handle(svc):
            time.sleep(2)


if __name__ == "__main__":
    main()
