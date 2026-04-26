"""LLM call cost tracking. Spec §4."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CostSnapshot:
    """Frozen snapshot of cost state at a point in time."""
    total_usd: float
    tokens_in: int
    tokens_out: int
    n_calls: int


def cost_delta(before: CostSnapshot, after: CostSnapshot) -> dict:
    """Tokens/cost incurred between two snapshots."""
    return {
        "cost_usd": round(after.total_usd - before.total_usd, 6),
        "tokens_in": after.tokens_in - before.tokens_in,
        "tokens_out": after.tokens_out - before.tokens_out,
        "n_calls": after.n_calls - before.n_calls,
    }

# Prices: (input_usd_per_1M, output_usd_per_1M). Approximate 2026-Q2.
# Keys are canonical "provider/model" (no leading "openrouter/" prefix).
# record() strips "openrouter/" before lookup so full ModelSpec strings work.
PRICES: dict[str, tuple[float, float]] = {
    # Tier A — orchestration (GPT-5.x with reasoning_effort=high)
    "openai/gpt-5.5":                       (5.0,    30.0),
    "openai/gpt-5.5-pro":                   (30.0,   180.0),
    "openai/gpt-5":                         (1.25,   10.0),
    "openai/gpt-5-mini":                    (0.25,   2.0),
    "openai/gpt-5-nano":                    (0.05,   0.4),
    "openai/gpt-5.4":                       (2.5,    15.0),
    "openai/gpt-5.4-mini":                  (0.75,   4.5),
    # Tier B — smart-cheap (per-iter heavy)
    "deepseek/deepseek-v4-pro":             (0.435,  0.870),
    "deepseek/deepseek-v4-flash":           (0.140,  0.280),
    "deepseek/deepseek-v3.2":               (0.252,  0.378),
    "deepseek/deepseek-chat-v3.1":          (0.150,  0.750),
    "moonshotai/kimi-k2.6":                 (0.745,  4.655),
    "moonshotai/kimi-k2.5":                 (0.440,  2.000),
    "moonshotai/kimi-k2-0905":              (0.400,  2.000),
    "moonshotai/kimi-k2":                   (0.570,  2.300),
    "z-ai/glm-5.1":                         (1.050,  3.500),
    "z-ai/glm-5":                           (0.600,  2.080),
    "z-ai/glm-4.6":                         (0.390,  1.900),
    "z-ai/glm-4.5":                         (0.600,  2.200),
    "z-ai/glm-4.5-air":                     (0.130,  0.850),
    "minimax/minimax-m2.5":                 (0.150,  1.150),
    "minimax/minimax-m2":                   (0.255,  1.000),
    "qwen/qwen3-30b-a3b-instruct-2507":     (0.090,  0.300),
    "qwen/qwen3.5-flash-02-23":             (0.065,  0.260),
    "qwen/qwen-plus":                       (0.260,  0.780),
    "xiaomi/mimo-v2.5-pro":                 (1.000,  3.000),
    "xiaomi/mimo-v2.5":                     (0.400,  2.000),
    "xiaomi/mimo-v2-flash":                 (0.090,  0.290),
    # Legacy entries (keep for back-compat with old loops)
    "anthropic/claude-opus-4-7":            (15.0,   75.0),
    "anthropic/claude-sonnet-4-6":          (3.0,    15.0),
    "anthropic/claude-sonnet-4-5":          (3.0,    15.0),
    "anthropic/claude-haiku-4-5":           (0.8,    4.0),
    "google/gemini-2.5-flash":              (0.075,  0.30),
    "openai/gpt-4.1-mini":                  (0.15,   0.60),
    "deepseek/deepseek-chat":               (0.27,   1.10),
}
_FALLBACK = (1.0, 2.0)  # very rough — only fires for unknown models


@dataclass
class CostMeter:
    total_usd: float = 0.0
    by_provider: dict[str, dict] = field(default_factory=dict)

    def record(self, *, provider: str, tokens_in: int, tokens_out: int) -> float:
        # Strip provider-route prefix if present (e.g. "openrouter/openai/gpt-5.5" → "openai/gpt-5.5").
        lookup_key = provider
        if lookup_key.startswith("openrouter/"):
            lookup_key = lookup_key[len("openrouter/"):]
        p_in, p_out = PRICES.get(lookup_key, _FALLBACK)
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

    def snapshot(self) -> CostSnapshot:
        """Capture current state for later delta computation."""
        tin = sum(b["tokens_in"] for b in self.by_provider.values())
        tout = sum(b["tokens_out"] for b in self.by_provider.values())
        ncalls = sum(b["calls"] for b in self.by_provider.values())
        return CostSnapshot(total_usd=self.total_usd, tokens_in=tin, tokens_out=tout, n_calls=ncalls)
