import json
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from template_scraper.costs import Usage
from template_scraper.template import Template

ROOT = Path(__file__).resolve().parent.parent


def ref(name: str) -> Template:
    return Template.model_validate_json((ROOT / "corpus/reference" / f"{name}.json").read_text())


def page(site: str, layout: str, n: int) -> str:
    return (ROOT / "corpus/sites" / site / layout / f"page-{n}.html").read_text(encoding="utf-8")


def truth(site: str, n: int) -> list[dict]:
    return json.loads((ROOT / "corpus/sites" / site / "truth.json").read_text())[f"page-{n}.html"]


class ScriptedLLM:
    """Returns the given templates in order, like a model that improves with feedback."""

    model = "scripted"

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.prompts: list[str] = []

    def structured(self, step, system, user, schema):
        self.prompts.append(user)
        out = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        return (out if isinstance(out, schema) else schema.model_validate(out)), Usage(self.model, step, 1000, 200)


@pytest.fixture(scope="session")
def testweb():
    from template_scraper.testweb import app

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
