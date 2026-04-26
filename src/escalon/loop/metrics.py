"""Aggregate per-run Traces into LineageMetrics. Spec Task 5."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, field
from typing import Any

from ..agents.base import Trace
from .cost_meter import PRICES, _FALLBACK


@dataclass
class LineageMetrics:
    """Aggregated efficiency atoms for a lineage node (N eval samples)."""

    tokens_in_total: int = 0
    tokens_out_total: int = 0
    reasoning_tokens_total: int = 0
    cost_usd: float = 0.0
    latency_ms_p50: int = 0
    latency_ms_p95: int = 0
    turns_avg: float = 0.0
    tool_turns_avg: float = 0.0
    n_samples: int = 0
    score_ci_low: float = 0.0
    score_ci_high: float = 0.0
    score_std: float = 0.0


def _percentile_int(values: list[int], pct: float) -> int:
    """Return percentile of a sorted-or-unsorted list of ints."""
    if not values:
        return 0
    s = sorted(values)
    idx = int(len(s) * pct / 100)
    idx = min(idx, len(s) - 1)
    return s[idx]


def _cost_for_trace(trace: Trace) -> float:
    """Sum cost across all steps. Uses step.meta['model'] when present."""
    total = 0.0
    for step in trace.steps:
        model_key = step.meta.get("model", "")
        p_in, p_out = PRICES.get(model_key, _FALLBACK)
        cost = (step.tokens_in / 1_000_000) * p_in + (step.tokens_out / 1_000_000) * p_out
        total += cost
    return total


def bootstrap_ci_95(
    values: list[float],
    *,
    n_resamples: int = 1000,
    seed: int = 0,
) -> tuple[float, float]:
    """Deterministic bootstrap percentile 95% CI for a list of floats.

    Returns (lo, hi). Returns (0.0, 0.0) for empty list.
    Single-element list returns (value, value).
    """
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return values[0], values[0]

    rng = random.Random(seed)
    n = len(values)
    means: list[float] = []
    for _ in range(n_resamples):
        sample = [rng.choice(values) for _ in range(n)]
        means.append(statistics.mean(sample))
    means.sort()
    lo_idx = int(0.025 * n_resamples)
    hi_idx = int(0.975 * n_resamples)
    hi_idx = min(hi_idx, len(means) - 1)
    return means[lo_idx], means[hi_idx]


def aggregate_lineage_metrics(
    traces: list[Trace],
    scores: list[float],
) -> LineageMetrics:
    """Aggregate a list of eval traces + their scores into LineageMetrics."""
    if not traces:
        return LineageMetrics()

    tokens_in_total = 0
    tokens_out_total = 0
    reasoning_tokens_total = 0
    cost_usd = 0.0
    latencies: list[int] = []
    turns_list: list[float] = []

    for trace in traces:
        for step in trace.steps:
            tokens_in_total += step.tokens_in
            tokens_out_total += step.tokens_out
            reasoning_tokens_total += step.reasoning_tokens
            if step.latency_ms:
                latencies.append(step.latency_ms)
        cost_usd += _cost_for_trace(trace)
        turns_list.append(float(len(trace.steps)))

    ci_lo, ci_hi = bootstrap_ci_95(scores)
    score_std = statistics.stdev(scores) if len(scores) > 1 else 0.0

    return LineageMetrics(
        tokens_in_total=tokens_in_total,
        tokens_out_total=tokens_out_total,
        reasoning_tokens_total=reasoning_tokens_total,
        cost_usd=cost_usd,
        latency_ms_p50=_percentile_int(latencies, 50),
        latency_ms_p95=_percentile_int(latencies, 95),
        turns_avg=statistics.mean(turns_list) if turns_list else 0.0,
        tool_turns_avg=0.0,  # tool-call counting deferred
        n_samples=len(traces),
        score_ci_low=ci_lo,
        score_ci_high=ci_hi,
        score_std=score_std,
    )
