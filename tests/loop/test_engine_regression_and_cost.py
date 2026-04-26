"""Engine regression spot-check wiring and cost-cap halt. Spec §6.5, §4."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.cost_meter import CostMeter
from escalon.loop.engine import run_loop
from escalon.loop.events import EventEmitter


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_regression_rolls_back_acceptance():
    """Variant scores high on full batch but low on spot-check resample -> regression detected, not accepted."""

    # Track which call we're in: 3 noise-floor runs, 1 variant eval, then spot-check samples
    call_log = {"n": 0, "batch_sizes": []}

    async def fake_eval(spec, batch):
        call_log["n"] += 1
        call_log["batch_sizes"].append(len(batch))
        # First 3 calls = noise floor @ 0.50; 4th = variant full batch @ 0.70; rest (spot-check singles) @ 0.30
        if call_log["n"] <= 3:
            score = 0.50
        elif len(batch) > 1:
            score = 0.70                                                # variant full batch high
        else:
            score = 0.30                                                # spot-check singles LOW -> regression
        return [Trace(agent_id="t", input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.2, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        return AgentVersion(
            id="v1", spec=agent.spec.with_block("b0", prompt="p+"),
            score=0.0, layer=0,
        )

    emitter = EventEmitter(loop_id="L")
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": f"x{i}"} for i in range(5)],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=1, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        emitter=emitter,
    )

    regression_events = [e for e in emitter.all() if e.kind == "regression_detected"]
    assert len(regression_events) == 1, f"expected 1 regression event, got {len(regression_events)}"
    # Variant was NOT promoted -- current_best is still baseline v0
    assert result.current_best.id == "v0"


@pytest.mark.asyncio
async def test_cost_meter_drives_budget_exhaustion():
    """CostMeter accumulates, budget.max_cost_usd triggers halt."""
    cm = CostMeter()

    async def fake_eval(spec, batch):
        cm.record(provider="anthropic/claude-sonnet-4-5", tokens_in=1_000_000, tokens_out=500_000)
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return None                                                     # skip variants; just rack up baseline cost

    async def fake_apply(agent, pick, fails, rubric):
        raise AssertionError("unreachable")

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=100, max_cost_usd=5.0, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        cost_meter=cm,
    )
    # 3 noise-floor runs * ~$10.50/call = ~$31.50 -> budget_cost triggered before any iter
    assert result.halt_reason == "budget_cost"
    assert cm.total_usd >= 5.0
