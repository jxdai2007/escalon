"""Tests for Phase 6 / D1 reflection module + engine hook."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.reflect import ReflectionNote, synthesize_reflection
from escalon.loop.storage import init_schema


def test_synthesize_reflection_accepted():
    note = synthesize_reflection(
        iter_n=3,
        diagnosis_root_cause="weak prompt",
        last_pick={"strategy": "prompt-rewrite", "target": "b0", "rationale": "x"},
        last_delta=0.05,
        accepted=True,
        plateau_counter=0,
        recent_strategies=["prompt-rewrite"],
    )
    assert isinstance(note, ReflectionNote)
    assert note.iter_n == 3
    assert "accepted" in note.summary.lower()
    assert "+0.050" in note.summary
    assert "paying off" in note.next_hypothesis.lower()
    assert note.plateau_pressure == 0


def test_synthesize_reflection_rejected_diversifies_on_repeat():
    note = synthesize_reflection(
        iter_n=4, diagnosis_root_cause="weak prompt",
        last_pick={"strategy": "prompt-rewrite", "target": "b0", "rationale": "x"},
        last_delta=-0.01, accepted=False, plateau_counter=2,
        recent_strategies=["prompt-rewrite", "prompt-rewrite", "prompt-rewrite"],
    )
    assert "rejected" in note.summary.lower()
    assert "plateau pressure" in note.summary.lower()
    assert "diversify" in note.next_hypothesis.lower()
    assert note.extras["repeating_family"] is True


def test_synthesize_reflection_handles_missing_pick():
    note = synthesize_reflection(
        iter_n=1, diagnosis_root_cause="cause",
        last_pick=None, last_delta=0.0, accepted=False,
        plateau_counter=0, recent_strategies=None,
    )
    assert "unknown" in note.summary
    assert note.extras["recent_strategies"] == []


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "loops.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def _spec():
    return AgentSpec(
        agent_id="test", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_engine_emits_reflection_per_iteration(conn):
    """run_loop emits reflection_emitted once per iteration body."""
    async def fake_eval(s, batch):
        score = 0.5 + 0.05 * len(s.blocks[0].prompt)
        score = min(score, 0.95)
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="weak prompt")

    async def fake_pick(**kwargs):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    async def fake_apply(agent, pick, failure_examples, rubric):
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{len(new_spec.blocks[0].prompt)}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=2, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L_reflect",
    )
    assert result.iterations == 2

    rows = conn.execute(
        "SELECT data_json FROM events WHERE loop_id=? AND kind='reflection_emitted' ORDER BY sequence_id",
        ("L_reflect",),
    ).fetchall()
    assert len(rows) == 2
    import json
    payloads = [json.loads(r["data_json"]) for r in rows]
    assert all("summary" in p for p in payloads)
    assert all("next_hypothesis" in p for p in payloads)
    assert payloads[0]["iter_n"] == 1
    assert payloads[1]["iter_n"] == 2
