"""Engine error paths. Spec §3, §6.2, §6.6."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.errors import BuildError
from escalon.loop.events import EventEmitter


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_build_error_counts_toward_plateau():
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        raise BuildError("codegen_unparseable", "bad syntax")

    emitter = EventEmitter(loop_id="L")
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        emitter=emitter,
    )
    assert result.halt_reason == "plateau"
    build_failed_events = [e for e in emitter.all() if e.kind == "variant_build_failed"]
    assert len(build_failed_events) >= 1


@pytest.mark.asyncio
async def test_none_pick_counts_toward_plateau():
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return None

    async def fake_apply(agent, pick, fails, rubric):
        raise AssertionError("unreachable")

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "plateau"


@pytest.mark.asyncio
async def test_duplicate_rejected_not_counted_as_fail():
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        return AgentVersion(id="dup", spec=agent.spec, score=0.0, layer=0)

    emitter = EventEmitter(loop_id="L")
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=2, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        emitter=emitter,
    )
    dup_events = [e for e in emitter.all()
                  if e.kind == "variant_rejected" and e.data.get("reason") == "duplicate"]
    assert len(dup_events) >= 1
    assert result.halt_reason == "budget_iter"
