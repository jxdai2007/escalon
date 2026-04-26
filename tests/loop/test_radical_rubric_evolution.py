"""Tests for Phase 8 radical rubric evolution at plateau.

When state.plateau_counter reaches budget.plateau_patience, the engine:
1. Generates radical proposal (LLM, mocked here)
2. Persists pending_directive(kind="rubric_proposal")
3. Auto-pauses
4. Emits rubric_evolution_pending event

User then calls /rubric/approve or /rubric/reject. On approve, engine pops the
decision, swaps cfg.rubric, persists rubric_version, resets plateau counter,
emits rubric_evolved with trigger=radical, and continues. On reject, engine
emits rubric_evolution_rejected and budget halts as plateau.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, Rubric, RubricCriterion, StrategyPick
from escalon.loop import pause_registry
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import (
    init_schema,
    insert_loop,
    is_loop_paused,
)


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


@pytest.mark.asyncio
async def test_plateau_triggers_proposal_and_autopause(conn, monkeypatch):
    """Plateau hit → radical proposal generated, directive stored, engine paused."""
    monkeypatch.setenv("ESCALON_RADICAL_RUBRIC_EVOLUTION", "1")
    loop_id = "L_plateau"
    pause_registry.clear(loop_id)

    # Stub evolve_rubric_radical so no real LLM call
    proposed = Rubric(criteria=[
        RubricCriterion(name="newcrit", description="new approach", weight=1.0),
    ])

    async def stub_radical(*, prev_rubric, rationales, values_text, client=None, model=None):
        return proposed, "radical overhaul rationale"

    monkeypatch.setattr(
        "escalon.eval.rubric_evolution.evolve_rubric_radical", stub_radical,
    )
    monkeypatch.setattr(
        "escalon.loop.engine.evolve_rubric_radical", stub_radical, raising=False,
    )

    # eval always returns same low score → variants always rejected → plateau accumulates
    async def fake_eval(s, batch):
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=0.4) for r in batch], 0.4

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kwargs):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    apply_n = 0

    async def fake_apply(agent, pick, failure_examples, rubric):
        nonlocal apply_n
        apply_n += 1
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{apply_n}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "old", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
        accept_threshold=0.0,
    )
    insert_loop(conn, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json=cfg.budget.model_dump_json(), continues_from_loop_id=None,
                values_text="prefer concise outputs")

    task = asyncio.create_task(run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id=loop_id,
    ))

    # Plateau patience=2 with eval=0.4 (== baseline) → variants rejected → counter
    # increments each iter. After 2 rejected iters, plateau hook fires before
    # the 3rd budget check would halt. Poll for paused state without using
    # wait_for (which would cancel the task).
    for _ in range(40):
        await asyncio.sleep(0.05)
        if pause_registry.is_paused(loop_id):
            break
    assert not task.done()
    assert pause_registry.is_paused(loop_id)
    assert is_loop_paused(conn, loop_id=loop_id)

    # pending_directive of kind=rubric_proposal exists
    pending = conn.execute(
        "SELECT kind, payload_json FROM pending_directives WHERE loop_id=?",
        (loop_id,),
    ).fetchone()
    assert pending is not None
    assert pending["kind"] == "rubric_proposal"
    payload = json.loads(pending["payload_json"])
    assert payload["proposed_rubric"]["criteria"][0]["name"] == "newcrit"
    assert payload["trigger"] == "plateau"

    # rubric_evolution_pending event emitted
    events = conn.execute(
        "SELECT kind FROM events WHERE loop_id=? ORDER BY sequence_id", (loop_id,),
    ).fetchall()
    kinds = [e["kind"] for e in events]
    assert "rubric_evolution_pending" in kinds

    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, BaseException):
        pass


@pytest.mark.asyncio
async def test_approve_endpoint_swaps_rubric_and_resumes(tmp_path, monkeypatch):
    """Full flow: plateau → proposal → POST approve → engine swaps rubric + continues."""
    from fastapi.testclient import TestClient

    loop_id = "L_approve"
    pause_registry.clear(loop_id)
    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))

    # Set up DB with loop row + a pre-existing pending proposal (simulating engine state)
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json='{"max_iterations": 5, "plateau_patience": 2}',
                continues_from_loop_id=None)
    # Auto-pause to mimic engine state
    from escalon.loop.storage import set_loop_paused, set_pending_directive
    set_loop_paused(c, loop_id=loop_id, paused=True)
    pause_registry.pause(loop_id)
    proposal_payload = {
        "current_rubric": {"criteria": [{"name": "old", "description": "d", "weight": 1.0}]},
        "proposed_rubric": {
            "criteria": [
                {"name": "clarity", "description": "is the answer clear", "weight": 0.5},
                {"name": "tone", "description": "matches voice", "weight": 0.5},
            ],
        },
        "rationale": "user wants conciseness",
        "trigger": "plateau",
    }
    set_pending_directive(c, loop_id=loop_id, kind="rubric_proposal",
                          payload_json=json.dumps(proposal_payload),
                          expires_at="2099-01-01T00:00:00+00:00")
    c.close()

    from escalon.api.main import app
    client = TestClient(app)

    # User clicks approve with no body — uses stored proposal
    r = client.post(f"/api/loops/{loop_id}/rubric/approve", json={})
    assert r.status_code == 200, r.text
    assert r.json()["approved"] is True

    # pause_registry resumed
    assert not pause_registry.is_paused(loop_id)

    # pending_directive now has kind=rubric_decision (overwritten)
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    pending = c.execute(
        "SELECT kind, payload_json FROM pending_directives WHERE loop_id=?",
        (loop_id,),
    ).fetchone()
    assert pending is not None
    assert pending["kind"] == "rubric_decision"
    payload = json.loads(pending["payload_json"])
    assert payload["approved"] is True
    assert payload["rubric"]["criteria"][0]["name"] == "clarity"

    # paused col cleared
    assert not is_loop_paused(c, loop_id=loop_id)
    # loop_resumed event emitted
    kinds = [r["kind"] for r in c.execute(
        "SELECT kind FROM events WHERE loop_id=? ORDER BY sequence_id",
        (loop_id,)).fetchall()]
    assert "loop_resumed" in kinds
    c.close()


@pytest.mark.asyncio
async def test_reject_endpoint_resumes_with_rejection(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    loop_id = "L_reject"
    pause_registry.clear(loop_id)
    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))

    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json='{"max_iterations": 5, "plateau_patience": 2}',
                continues_from_loop_id=None)
    from escalon.loop.storage import set_loop_paused
    set_loop_paused(c, loop_id=loop_id, paused=True)
    pause_registry.pause(loop_id)
    c.close()

    from escalon.api.main import app
    client = TestClient(app)

    r = client.post(f"/api/loops/{loop_id}/rubric/reject")
    assert r.status_code == 200, r.text
    assert r.json()["approved"] is False
    assert not pause_registry.is_paused(loop_id)

    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    pending = c.execute(
        "SELECT kind, payload_json FROM pending_directives WHERE loop_id=?",
        (loop_id,),
    ).fetchone()
    assert pending is not None
    assert pending["kind"] == "rubric_decision"
    payload = json.loads(pending["payload_json"])
    assert payload["approved"] is False
    assert not is_loop_paused(c, loop_id=loop_id)
    c.close()


@pytest.mark.asyncio
async def test_approve_404_for_unknown_loop(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))
    c = sqlite3.connect(db_path, isolation_level=None)
    init_schema(c)
    c.close()

    from escalon.api.main import app
    client = TestClient(app)
    r = client.post("/api/loops/missing/rubric/approve", json={})
    assert r.status_code == 404
    r = client.post("/api/loops/missing/rubric/reject")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_approve_400_when_no_proposal_and_no_body_rubric(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    loop_id = "L_nopayload"
    db_path = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json='{"max_iterations": 5}', continues_from_loop_id=None)
    c.close()

    from escalon.api.main import app
    client = TestClient(app)
    r = client.post(f"/api/loops/{loop_id}/rubric/approve", json={})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_engine_applies_approved_rubric_after_resume(conn, monkeypatch):
    """Stage: paused engine + decision directive → resume → engine pops + swaps."""
    monkeypatch.setenv("ESCALON_RADICAL_RUBRIC_EVOLUTION", "1")
    loop_id = "L_apply"
    pause_registry.clear(loop_id)

    proposed = Rubric(criteria=[
        RubricCriterion(name="newcrit", description="new approach", weight=1.0),
    ])

    async def stub_radical(*, prev_rubric, rationales, values_text, client=None, model=None):
        return proposed, "radical rationale"

    monkeypatch.setattr(
        "escalon.eval.rubric_evolution.evolve_rubric_radical", stub_radical,
    )
    monkeypatch.setattr(
        "escalon.loop.engine.evolve_rubric_radical", stub_radical, raising=False,
    )

    eval_calls = 0

    async def fake_eval(s, batch):
        nonlocal eval_calls
        eval_calls += 1
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=0.4) for r in batch], 0.4

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kwargs):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    apply_n = 0

    async def fake_apply(agent, pick, failure_examples, rubric):
        nonlocal apply_n
        apply_n += 1
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{apply_n}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "old", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
        accept_threshold=0.0,
    )
    insert_loop(conn, loop_id=loop_id, agent_id="test", mode="one_shot",
                budget_json=cfg.budget.model_dump_json(), continues_from_loop_id=None)

    task = asyncio.create_task(run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id=loop_id,
    ))

    # Wait until paused at plateau
    for _ in range(40):
        await asyncio.sleep(0.05)
        if pause_registry.is_paused(loop_id):
            break
    assert pause_registry.is_paused(loop_id), "engine should have auto-paused"

    # Simulate user approve: store decision + resume
    from escalon.loop.storage import set_pending_directive
    decision_payload = {
        "approved": True,
        "rubric": {
            "criteria": [
                {"name": "newcrit", "description": "new approach", "weight": 1.0},
            ],
        },
        "rationale": "approved",
    }
    set_pending_directive(conn, loop_id=loop_id, kind="rubric_decision",
                          payload_json=json.dumps(decision_payload),
                          expires_at="2099-01-01T00:00:00+00:00")
    pause_registry.resume(loop_id)

    # Engine should now resume, apply rubric, reset plateau, then either iterate or
    # eventually finish. Wait for it to finish.
    try:
        result = await asyncio.wait_for(task, timeout=3.0)
    except asyncio.TimeoutError:
        task.cancel()
        try:
            await task
        except BaseException:
            pass
        pytest.fail("engine did not finish after approval")

    # rubric_evolved event with trigger=radical
    rows = conn.execute(
        "SELECT kind, data_json FROM events WHERE loop_id=? AND kind='rubric_evolved'",
        (loop_id,),
    ).fetchall()
    assert len(rows) >= 1
    radical_evolved = [r for r in rows if json.loads(r["data_json"]).get("trigger") == "radical"]
    assert len(radical_evolved) >= 1, f"expected radical rubric_evolved, got {[json.loads(r['data_json']) for r in rows]}"

    # rubric_versions row created with generated_from='radical_user_approved'
    versions = conn.execute(
        "SELECT generated_from FROM rubric_versions WHERE loop_id=?", (loop_id,),
    ).fetchall()
    assert any(v["generated_from"] == "radical_user_approved" for v in versions)
