"""LLM port and adapters. Template generation and repair ask for a validated pydantic object; adapters
return it with the token usage of the call.

- ClaudeLLM: Anthropic SDK, structured output (messages.parse). Production default.
- OllamaLLM: a local model with a JSON schema constrained output. Free, used for local runs and evals.
- ReplayLLM: records calls of another adapter to a JSONL file and replays them, so tests
  and CI run the real agent code without a model or network.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .costs import Usage

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """The model call failed or returned something unusable."""


class LLMRefusal(LLMError):
    """The model declined the request (stop_reason == "refusal")."""


class LLM(Protocol):
    model: str

    def structured(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]: ...


class ClaudeLLM:
    def __init__(
        self,
        model: str = "claude-opus-5-5",
        max_tokens: int = 16000,
        client: object | None = None,
    ):
        import anthropic

        self.model = model
        self.max_tokens = max_tokens
        # Zero-arg client: ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or an `ant auth login` profile.
        self.client = client or anthropic.Anthropic(max_retries=3, timeout=120.0)
        self._anthropic = anthropic

    def structured(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        started = time.perf_counter()
        try:
            response = self.client.messages.parse(  # type: ignore[attr-defined]
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
        except self._anthropic.RateLimitError as e:
            raise LLMError(f"rate limited after retries: {e}") from e
        except self._anthropic.APIStatusError as e:
            raise LLMError(f"Claude API {e.status_code}: {e.message}") from e
        except self._anthropic.APIConnectionError as e:
            raise LLMError(f"Claude API unreachable: {e}") from e
        if response.stop_reason == "refusal":
            raise LLMRefusal(f"model declined: {getattr(response.stop_details, 'category', None)}")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise LLMError(f"no structured output (stop_reason={response.stop_reason})")
        u = response.usage
        usage = Usage(
            model=self.model,
            step=step,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            seconds=time.perf_counter() - started,
        )
        return response.parsed_output, usage


class OllamaLLM:
    def __init__(
        self,
        model: str = "qwen3.5:4b",
        base_url: str = "http://127.0.0.1:11437",
        timeout: float = 600.0,
        think: bool = False,
    ):
        self.model = model
        self.think = think
        # Retries set this above 0 so a second attempt is not the same answer again.
        self.temperature = 0.0
        self.http = httpx.Client(base_url=base_url, timeout=timeout)

    def structured(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        started = time.perf_counter()
        try:
            r = self.http.post(
                "/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "think": self.think,
                    "format": schema.model_json_schema(),
                    "options": {
                        "temperature": self.temperature,
                        "seed": 7,
                        "num_ctx": 16384,
                    },
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama call failed: {e}") from e
        body = r.json()
        try:
            obj = schema.model_validate_json(body["message"]["content"])
        except (ValidationError, KeyError) as e:
            raise LLMError(f"Ollama returned invalid {schema.__name__}: {e}") from e
        usage = Usage(
            model=self.model,
            step=step,
            input_tokens=body.get("prompt_eval_count", 0),
            output_tokens=body.get("eval_count", 0),
            seconds=time.perf_counter() - started,
        )
        return obj, usage


class ReplayLLM:
    """mode="record": call the inner adapter and append to the file. mode="replay": read only."""

    def __init__(
        self,
        path: Path,
        mode: str = "replay",
        inner: LLM | None = None,
        model: str | None = None,
        think: bool | None = None,
    ):
        if mode not in ("record", "replay"):
            raise ValueError(mode)
        if mode == "record" and inner is None:
            raise ValueError("record mode needs an inner adapter")
        self.path, self.mode, self.inner = Path(path), mode, inner
        self.model = model or (inner.model if inner else "replay")
        self._think = bool(getattr(inner, "think", False)) if think is None else think
        self._temperature = 0.0
        self._lock = threading.Lock()
        self._cache: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._cache[row["key"]] = row

    # Settings the generation loop changes between attempts. Kept here (so replay builds the same
    # keys as the recording run) and passed on to the wrapped model when there is one.
    @property
    def think(self) -> bool:
        return self._think

    @think.setter
    def think(self, value: bool) -> None:
        self._think = value
        if self.inner is not None and hasattr(self.inner, "think"):
            self.inner.think = value  # type: ignore[attr-defined]

    @property
    def temperature(self) -> float:
        return self._temperature

    @temperature.setter
    def temperature(self, value: float) -> None:
        self._temperature = value
        if self.inner is not None and hasattr(self.inner, "temperature"):
            self.inner.temperature = value  # type: ignore[attr-defined]

    def key(self, step: str, system: str, user: str, schema: type[BaseModel]) -> str:
        # Settings are part of the key: a retry without thinking is a different call.
        settings = [self.think, self.temperature] if (self.think or self.temperature) else []
        # The output schema is part of the key too: a changed schema must not reuse old answers.
        shape = hashlib.sha256(json.dumps(schema.model_json_schema(), sort_keys=True).encode()).hexdigest()[:12]
        raw = json.dumps([self.model, step, system, user, schema.__name__, shape, *settings], ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def structured(self, step: str, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        k = self.key(step, system, user, schema)
        row = self._cache.get(k)
        if row is not None:
            try:
                return schema.model_validate(row["output"]), Usage(model=self.model, step=step, **row["usage"])
            except ValidationError as e:
                if self.mode == "replay":
                    raise LLMError(f"recorded {schema.__name__} no longer valid: {e}") from e
                # Record mode: ask the model again.
        if self.mode == "replay":
            raise LLMError(f"no recording for {step} ({k}); run with TS_LLM=record")
        assert self.inner is not None
        obj, usage = self.inner.structured(step, system, user, schema)
        row = {
            "key": k,
            "step": step,
            "output": obj.model_dump(mode="json"),
            "usage": {
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_read_tokens": usage.cache_read_tokens,
                "seconds": round(usage.seconds, 3),
            },
        }
        with self._lock:
            self._cache[k] = row
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=True) + "\n")
        return obj, usage


def llm_from_env(env: dict[str, str]) -> LLM:
    """TS_LLM: claude | ollama | replay | record (records the ollama or claude adapter)."""
    kind = env.get("TS_LLM", "replay")
    model = env.get("TS_MODEL")
    recordings = Path(env.get("TS_RECORDINGS", "evals/recordings/templates.jsonl"))
    if kind == "claude":
        return ClaudeLLM(model=model or "claude-opus-5-5")
    if kind == "ollama":
        # Templates are written once per layout, so the model may think first (TS_THINK=0 turns it off).
        return OllamaLLM(
            model=model or "qwen3.5:4b",
            base_url=env.get("OLLAMA_URL", "http://127.0.0.1:11437"),
            think=env.get("TS_THINK", "1") == "1",
        )
    if kind == "record":
        inner: LLM = (
            ClaudeLLM(model=model)
            if model and model.startswith("claude")
            else OllamaLLM(
                model=model or "qwen3.5:4b",
                base_url=env.get("OLLAMA_URL", "http://127.0.0.1:11437"),
            )
        )
        return ReplayLLM(recordings, "record", inner)
    return ReplayLLM(recordings, "replay", model=model or "qwen3.5:4b")
