"""Engine writes events + lineage to SQLite. Spec §1 event-sourced, §7 storage."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import get_events_since, load_lineage_nodes


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_events_persisted_to_db(tmp_db):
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
        budget=Budget(max_iterations=2, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=tmp_db,
    )
    events = get_events_since(tmp_db, loop_id=result.loop_id, since_sequence_id=0)
    kinds = [e["kind"] for e in events]
    assert "baseline_scored" in kinds
    assert "iteration_start" in kinds
    nodes = load_lineage_nodes(tmp_db, loop_id=result.loop_id)
    assert len(nodes) >= 1
    assert nodes[0]["id"] == "v0"
