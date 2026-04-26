"""Tests for Phase 7 pause/resume.

Engine blocks at iteration boundary when pause_event is cleared, unblocks on
resume. API endpoints toggle pause_registry + persist `paused` col + emit
loop_paused/loop_resumed events.
"""
from __future__ import annotations

import asyncio
import sqlite3

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop import pause_registry
from escalon.loop.storage import init_schema, insert_loop, is_loop_paused


def _spec():
    return AgentSpec(
        agent_id="test", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "loops.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_pause_event_default_set():
    """Fresh event = set (engine doesn't block by default)."""
    pause_registry.clear("L_default")
    ev = pause_registry.get_pause_event("L_default")
    assert ev.is_set()
    assert not pause_registry.is_paused("L_default")


def test_pause_clears_event_resume_sets_it():
    pause_registry.clear("L_toggle")
    pause_registry.pause("L_toggle")
    assert pause_registry.is_paused("L_toggle")
    pause_registry.resume("L_toggle")
    assert not pause_registry.is_paused("L_toggle")


@pytest.mark.asyncio
async def test_engine_blocks_when_paused_unblocks_on_resume(conn):
    """Engine paused mid-run halts iteration; resume lets it finish."""
    loop_id = "L_block"
    pause_registry.clear(loop_id)

    iter_marks: list[int] = []

    async def fake_eval(s, batch):
        iter_marks.append(1)
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kwargs):
        return StrategyPick(strategy="prompt-rewrite", target="b0", expected_gain=0.05, rationale="r")

    async def fake_apply(agent, pick, failure_examples, rubric):
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{len(new_spec.blocks[0].prompt)}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=2, plateau_patience=None),
    )

    insert_loop(conn, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json=cfg.budget.model_dump_json(), continues_from_loop_id=None)

    # Pause BEFORE the engine starts → should block at iter 1 boundary
    pause_registry.pause(loop_id)

    task = asyncio.create_task(run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id=loop_id,
    ))

    # Give baseline scoring a chance to run, then verify task is still alive
    # but blocked at the pause-await (no iterations completed).
    await asyncio.sleep(0.1)
    assert not task.done(), "task ended unexpectedly"

    # Resume — engine should now drain budget
    pause_registry.resume(loop_id)
    result = await asyncio.wait_for(task, timeout=2.0)
    assert result.halt_reason == "budget_iter"
    assert result.iterations == 2


@pytest.mark.asyncio
async def test_pause_endpoint_persists_and_emits(tmp_path, monkeypatch):
    """POST /pause + /resume toggle DB col, registry, and emit events."""
    from fastapi.testclient import TestClient

    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))

    # init schema + insert a loop row directly
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id="L_api", agent_id="test", mode="one_shot",
                budget_json='{"max_iterations": 1}', continues_from_loop_id=None)
    c.close()

    from escalon.api.main import app
    client = TestClient(app)

    r = client.post("/api/loops/L_api/pause")
    assert r.status_code == 200
    assert r.json()["paused"] is True

    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    assert is_loop_paused(c, loop_id="L_api")
    pause_kinds = [r["kind"] for r in c.execute(
        "SELECT kind FROM events WHERE loop_id=?", ("L_api",)).fetchall()]
    assert "loop_paused" in pause_kinds
    c.close()
    assert pause_registry.is_paused("L_api")

    r = client.post("/api/loops/L_api/resume")
    assert r.status_code == 200
    assert r.json()["paused"] is False

    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    assert not is_loop_paused(c, loop_id="L_api")
    kinds = [r["kind"] for r in c.execute(
        "SELECT kind FROM events WHERE loop_id=? ORDER BY sequence_id", ("L_api",)).fetchall()]
    assert kinds == ["loop_paused", "loop_resumed"]
    c.close()
    assert not pause_registry.is_paused("L_api")


@pytest.mark.asyncio
async def test_pause_404_for_unknown_loop(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))
    c = sqlite3.connect(db_path, isolation_level=None)
    init_schema(c)
    c.close()

    from escalon.api.main import app
    client = TestClient(app)
    r = client.post("/api/loops/L_missing/pause")
    assert r.status_code == 404
    r = client.post("/api/loops/L_missing/resume")
    assert r.status_code == 404
