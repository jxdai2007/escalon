"""Tests for orchestrator runner — parallel variants + winner pick."""

from __future__ import annotations

import asyncio

import pytest

from escalon.agents.base import AgentSpec, Block, Trace, register_runner
from escalon.api.models import StrategyPick
from escalon.orchestrator.runner import (
    run_baseline,
    run_optimization,
    run_variants,
)
from escalon.strategies.base import register as register_strategy


# A dummy agent that returns a trace scored by row["expected"] and spec.meta["boost"].
@register_runner("_test_orch_agent")
async def _dummy_run(spec: AgentSpec, row: dict) -> Trace:
    boost = float(spec.meta.get("boost", 0.0))
    score = float(row["expected"]) + boost
    return Trace(
        agent_id=spec.agent_id,
        input=row,
        steps=[],
        final_output=f"score={score}",
        passed=score >= 0.5,
        meta={"raw_score": score},
    )


# Dummy strategy: adds a fixed boost to spec.meta
@register_strategy("_test_boost_plus_0_3")
async def _boost_strategy(agent, target, failures):  # noqa: ANN001
    new_meta = dict(agent.meta)
    new_meta["boost"] = new_meta.get("boost", 0.0) + 0.3
    return AgentSpec(
        agent_id=agent.agent_id,
        archetype=agent.archetype,
        task_description=agent.task_description,
        blocks=list(agent.blocks),
        tools=list(agent.tools),
        meta=new_meta,
    )


@register_strategy("_test_boost_minus_0_5")
async def _bad_strategy(agent, target, failures):  # noqa: ANN001
    new_meta = dict(agent.meta)
    new_meta["boost"] = new_meta.get("boost", 0.0) - 0.5
    return AgentSpec(
        agent_id=agent.agent_id,
        archetype=agent.archetype,
        task_description=agent.task_description,
        blocks=list(agent.blocks),
        tools=list(agent.tools),
        meta=new_meta,
    )


@register_strategy("_test_strategy_raises")
async def _raises_strategy(agent, target, failures):  # noqa: ANN001
    raise RuntimeError("boom")


async def _score_raw(trace: Trace) -> float:
    return float(trace.meta.get("raw_score", 0.0))


def _mk_spec() -> AgentSpec:
    return AgentSpec(
        agent_id="_test_orch_agent",
        archetype="solo",
        task_description="test",
        blocks=[Block(id="x", name="x", prompt="p", model="m")],
    )


def _mk_rows(scores: list[float]) -> list[dict]:
    return [{"expected": s} for s in scores]


# --- baseline ---


def test_run_baseline_computes_mean_score() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.0, 0.5, 1.0])
    result = asyncio.run(run_baseline(spec, rows, score_fn=_score_raw))
    assert len(result.traces) == 3
    assert result.mean_score == pytest.approx(0.5)


# --- variants ---


def test_run_optimization_picks_winning_variant() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.2, 0.3, 0.4])   # baseline mean = 0.3

    picks = [
        StrategyPick(strategy="_test_boost_plus_0_3", target="x", expected_gain=0.3,
                     rationale="boost", expected_cost=1),
        StrategyPick(strategy="_test_boost_minus_0_5", target="x", expected_gain=0.0,
                     rationale="worse", expected_cost=1),
    ]
    outcome = asyncio.run(run_optimization(spec, picks, rows, score_fn=_score_raw))
    assert outcome.status == "improved"
    assert outcome.winner is not None
    assert outcome.winner.pick.strategy == "_test_boost_plus_0_3"
    # winner mean = 0.3 + 0.3 = 0.6
    assert outcome.winner.mean_score == pytest.approx(0.6)
    assert outcome.baseline.mean_score == pytest.approx(0.3)


def test_run_optimization_no_improvement() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.5, 0.5, 0.5])
    picks = [StrategyPick(strategy="_test_boost_minus_0_5", target="x", expected_gain=0.0,
                           rationale="", expected_cost=1)]
    outcome = asyncio.run(run_optimization(spec, picks, rows, score_fn=_score_raw))
    assert outcome.status == "no_improvement"
    assert outcome.winner is None


def test_run_optimization_handles_strategy_exception() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.5])
    picks = [StrategyPick(strategy="_test_strategy_raises", target="x", expected_gain=0.0,
                           rationale="", expected_cost=1)]
    outcome = asyncio.run(run_optimization(spec, picks, rows, score_fn=_score_raw))
    assert outcome.status == "all_failed"
    assert outcome.variants[0].error is not None
    assert "boom" in outcome.variants[0].error


def test_run_optimization_unknown_strategy_is_error() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.5])
    picks = [StrategyPick(strategy="nonexistent-strategy", target="x", expected_gain=0.0,
                           rationale="", expected_cost=1)]
    outcome = asyncio.run(run_optimization(spec, picks, rows, score_fn=_score_raw))
    assert outcome.status == "all_failed"
    assert outcome.variants[0].error is not None


def test_run_variants_parallel_preserves_baseline_order() -> None:
    spec = _mk_spec()
    rows = _mk_rows([0.3, 0.3])
    baseline = asyncio.run(run_baseline(spec, rows, score_fn=_score_raw))
    picks = [
        StrategyPick(strategy="_test_boost_plus_0_3", target="x", expected_gain=0.3,
                     rationale="", expected_cost=1),
        StrategyPick(strategy="_test_boost_minus_0_5", target="x", expected_gain=0.0,
                     rationale="", expected_cost=1),
    ]
    variants = asyncio.run(run_variants(baseline, picks, rows, score_fn=_score_raw))
    assert [v.pick.strategy for v in variants] == [
        "_test_boost_plus_0_3", "_test_boost_minus_0_5",
    ]
