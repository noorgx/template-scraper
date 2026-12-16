"""Token usage and cost per call. Prices are list prices per million tokens."""

from __future__ import annotations

from dataclasses import dataclass, field

# USD per 1M tokens (input, output). Local models cost nothing per token.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass(frozen=True)
class Usage:
    model: str
    step: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    seconds: float = 0.0

    @property
    def usd(self) -> float:
        price_in, price_out = PRICES.get(self.model, (0.0, 0.0))
        # Cache reads bill at 10% of the input price.
        billed_in = self.input_tokens + self.cache_read_tokens * 0.1
        return (billed_in * price_in + self.output_tokens * price_out) / 1_000_000


@dataclass
class Ledger:
    """Collects usage for one run; enforces the run budget."""

    budget_usd: float
    calls: list[Usage] = field(default_factory=list)

    def add(self, usage: Usage) -> None:
        self.calls.append(usage)

    @property
    def usd(self) -> float:
        return sum(u.usd for u in self.calls)

    def remaining(self) -> float:
        return self.budget_usd - self.usd

    def by_step(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for u in self.calls:
            s = out.setdefault(u.step, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "usd": 0.0})
            s["calls"] += 1
            s["input_tokens"] += u.input_tokens
            s["output_tokens"] += u.output_tokens
            s["usd"] += u.usd
        return out


class BudgetExceeded(RuntimeError):
    pass
