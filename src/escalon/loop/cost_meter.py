"""LLM call cost tracking. Spec §4."""

from __future__ import annotations

from dataclasses import dataclass, field

# Prices: (input_usd_per_1M, output_usd_per_1M). Approximate 2026-Q2.
PRICES: dict[str, tuple[float, float]] = {
    "anthropic/claude-opus-4-7": (15.0, 75.0),
    "anthropic/claude-sonnet-4-6": (3.0, 15.0),
    "anthropic/claude-sonnet-4-5": (3.0, 15.0),
    "anthropic/claude-haiku-4-5": (0.8, 4.0),
    "google/gemini-2.5-flash": (0.075, 0.30),
    "openai/gpt-4.1-mini": (0.15, 0.60),
    "deepseek/deepseek-chat": (0.27, 1.10),
}
_FALLBACK = (1.0, 2.0)


@dataclass
class CostMeter:
    total_usd: float = 0.0
    by_provider: dict[str, dict] = field(default_factory=dict)

    def record(self, *, provider: str, tokens_in: int, tokens_out: int) -> float:
        p_in, p_out = PRICES.get(provider, _FALLBACK)
        cost = (tokens_in / 1_000_000) * p_in + (tokens_out / 1_000_000) * p_out
        self.total_usd += cost
        bucket = self.by_provider.setdefault(
            provider, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0}
        )
        bucket["calls"] += 1
        bucket["tokens_in"] += tokens_in
        bucket["tokens_out"] += tokens_out
        bucket["usd"] += cost
        return cost
