"""Task 5 — LineageMetrics aggregator + bootstrap CI."""

import pytest

from escalon.agents.base import Trace, TraceStep
from escalon.loop.metrics import LineageMetrics, aggregate_lineage_metrics, bootstrap_ci_95


def _make_trace(
    *,
    tokens_in: int = 10,
    tokens_out: int = 5,
    reasoning_tokens: int = 0,
    latency_ms: int = 100,
    score: float = 0.8,
) -> tuple[Trace, float]:
    step = TraceStep(
        block_id="b1",
        block_name="draft",
        input_summary="x",
        output="y",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        reasoning_tokens=reasoning_tokens,
        latency_ms=latency_ms,
    )
    trace = Trace(agent_id="test", input={}, steps=[step], final_output="y")
    return trace, score


# ─── bootstrap_ci_95 ─────────────────────────────────────────────────────────

def test_bootstrap_ci_empty_returns_zeros():
    lo, hi = bootstrap_ci_95([])
    assert lo == 0.0
    assert hi == 0.0


def test_bootstrap_ci_single_value():
    lo, hi = bootstrap_ci_95([0.5])
    assert lo == pytest.approx(0.5)
    assert hi == pytest.approx(0.5)


def test_bootstrap_ci_deterministic():
    vals = [0.6, 0.7, 0.8, 0.9, 1.0]
    lo1, hi1 = bootstrap_ci_95(vals, n_resamples=1000, seed=0)
    lo2, hi2 = bootstrap_ci_95(vals, n_resamples=1000, seed=0)
    assert lo1 == lo2
    assert hi1 == hi2


def test_bootstrap_ci_lo_le_hi():
    vals = [0.3, 0.5, 0.7, 0.9]
    lo, hi = bootstrap_ci_95(vals)
    assert lo <= hi


# ─── aggregate_lineage_metrics ────────────────────────────────────────────────

def test_aggregate_token_totals():
    pairs = [
        _make_trace(tokens_in=10, tokens_out=5, reasoning_tokens=2),
        _make_trace(tokens_in=20, tokens_out=10, reasoning_tokens=3),
        _make_trace(tokens_in=30, tokens_out=15, reasoning_tokens=5),
    ]
    traces, scores = zip(*pairs)
    m = aggregate_lineage_metrics(list(traces), list(scores))
    assert m.tokens_in_total == 60
    assert m.tokens_out_total == 30
    assert m.reasoning_tokens_total == 10


def test_aggregate_n_samples():
    pairs = [_make_trace() for _ in range(3)]
    traces, scores = zip(*pairs)
    m = aggregate_lineage_metrics(list(traces), list(scores))
    assert m.n_samples == 3


def test_aggregate_latency_percentiles():
    latencies = [100, 200, 300]
    pairs = [_make_trace(latency_ms=lat) for lat in latencies]
    traces, scores = zip(*pairs)
    m = aggregate_lineage_metrics(list(traces), list(scores))
    assert m.latency_ms_p50 >= 100
    assert m.latency_ms_p95 >= m.latency_ms_p50


def test_aggregate_empty_returns_zeros():
    m = aggregate_lineage_metrics([], [])
    assert m.n_samples == 0
    assert m.tokens_in_total == 0
    assert m.cost_usd == pytest.approx(0.0)


def test_aggregate_score_ci_bounds():
    scores = [0.6, 0.7, 0.8, 0.9, 1.0]
    pairs = [_make_trace(score=s) for s in scores]
    traces, sc = zip(*pairs)
    m = aggregate_lineage_metrics(list(traces), list(sc))
    assert m.score_ci_low <= m.score_ci_high
    assert m.score_std >= 0.0
