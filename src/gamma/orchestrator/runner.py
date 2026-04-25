"""Orchestrator — parallel variant execution + winner selection. DESIGN §5.8.

Public surface:
  - `run_baseline(spec, rows, *, score_fn) -> BaselineRun`
  - `run_variants(spec, picks, rows, *, score_fn) -> list[VariantRun]`
  - `run_optimization(spec, picks, rows, *, score_fn) -> OptimizationOutcome`

Score functions live in `orchestrator.scores` so callers can plug in:
  - `score_ground_truth` (trace.passed) — for coder/rag
  - `score_via_rubric` (async, LLM-backed) — for humor and rubric-scored runs
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..agents.base import AgentSpec, Trace, get_runner
from ..api.models import StrategyPick
from ..strategies.base import get as get_strategy

ScoreFn = Callable[[Trace], Awaitable[float]]


@dataclass
class BaselineRun:
    spec: AgentSpec
    traces: list[Trace]
    scores: list[float]
    mean_score: float


@dataclass
class VariantRun:
    pick: StrategyPick
    spec: AgentSpec
    traces: list[Trace]
    scores: list[float]
    mean_score: float
    delta: float           # mean_score - baseline.mean_score
    error: str | None = None


@dataclass
class OptimizationOutcome:
    baseline: BaselineRun
    variants: list[VariantRun]
    winner: VariantRun | None
    status: str            # "improved" | "no_improvement" | "all_failed"
    meta: dict = field(default_factory=dict)


async def _run_agent_batch(
    spec: AgentSpec,
    rows: list[dict],
    score_fn: ScoreFn,
    *,
    concurrency: int = 5,
) -> tuple[list[Trace], list[float]]:
    """Run `spec` over `rows` with bounded concurrency. Score each trace."""
    runner = get_runner(spec.agent_id)
    sem = asyncio.Semaphore(concurrency)

    async def one(row: dict) -> Trace:
        async with sem:
            return await runner(spec, row)

    traces = await asyncio.gather(*[one(r) for r in rows], return_exceptions=True)
    clean: list[Trace] = []
    for t in traces:
        if isinstance(t, Exception):
            clean.append(Trace(agent_id=spec.agent_id, input={}, steps=[],
                               final_output="", meta={"error": f"{type(t).__name__}: {t}"}))
        else:
            clean.append(t)
    scores = await asyncio.gather(*[score_fn(t) for t in clean])
    return clean, [float(s) for s in scores]


async def run_baseline(
    spec: AgentSpec,
    rows: list[dict],
    *,
    score_fn: ScoreFn,
    concurrency: int = 5,
) -> BaselineRun:
    traces, scores = await _run_agent_batch(spec, rows, score_fn, concurrency=concurrency)
    mean = sum(scores) / len(scores) if scores else 0.0
    return BaselineRun(spec=spec, traces=traces, scores=scores, mean_score=mean)


async def _apply_and_score_variant(
    baseline: BaselineRun,
    pick: StrategyPick,
    rows: list[dict],
    score_fn: ScoreFn,
    concurrency: int,
) -> VariantRun:
    try:
        strategy = get_strategy(pick.strategy)
    except KeyError as e:
        return VariantRun(
            pick=pick, spec=baseline.spec, traces=[], scores=[],
            mean_score=0.0, delta=-baseline.mean_score, error=str(e),
        )
    # Pull failing traces from baseline as examples for the strategy to learn from.
    failing = [t for t, s in zip(baseline.traces, baseline.scores, strict=True) if s < 0.5]
    try:
        variant_spec = await strategy(baseline.spec, pick.target, failing)
    except Exception as e:  # noqa: BLE001
        return VariantRun(
            pick=pick, spec=baseline.spec, traces=[], scores=[],
            mean_score=0.0, delta=-baseline.mean_score,
            error=f"strategy.apply: {type(e).__name__}: {e}",
        )

    try:
        traces, scores = await _run_agent_batch(variant_spec, rows, score_fn, concurrency=concurrency)
    except Exception as e:  # noqa: BLE001
        return VariantRun(
            pick=pick, spec=variant_spec, traces=[], scores=[],
            mean_score=0.0, delta=-baseline.mean_score,
            error=f"variant.run: {type(e).__name__}: {e}",
        )
    mean = sum(scores) / len(scores) if scores else 0.0
    return VariantRun(
        pick=pick, spec=variant_spec, traces=traces, scores=scores,
        mean_score=mean, delta=mean - baseline.mean_score,
    )


async def run_variants(
    baseline: BaselineRun,
    picks: list[StrategyPick],
    rows: list[dict],
    *,
    score_fn: ScoreFn,
    concurrency: int = 5,
) -> list[VariantRun]:
    """Run every pick's variant on the SAME batch in parallel."""
    tasks = [
        _apply_and_score_variant(baseline, p, rows, score_fn, concurrency)
        for p in picks
    ]
    return await asyncio.gather(*tasks)


async def run_optimization(
    spec: AgentSpec,
    picks: list[StrategyPick],
    rows: list[dict],
    *,
    score_fn: ScoreFn,
    concurrency: int = 5,
) -> OptimizationOutcome:
    baseline = await run_baseline(spec, rows, score_fn=score_fn, concurrency=concurrency)
    variants = await run_variants(baseline, picks, rows, score_fn=score_fn, concurrency=concurrency)

    ok = [v for v in variants if v.error is None]
    if not ok:
        return OptimizationOutcome(
            baseline=baseline, variants=variants, winner=None, status="all_failed",
            meta={"n_picks": len(picks)},
        )
    winner = max(ok, key=lambda v: v.mean_score)
    if winner.mean_score <= baseline.mean_score:
        return OptimizationOutcome(
            baseline=baseline, variants=variants, winner=None, status="no_improvement",
            meta={"best_delta": winner.delta},
        )
    return OptimizationOutcome(
        baseline=baseline, variants=variants, winner=winner, status="improved",
        meta={"best_delta": winner.delta},
    )
