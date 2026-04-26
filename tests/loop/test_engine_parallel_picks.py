"""Tests for K-pick layer engine (Phase 5c).

The engine accepts either a single StrategyPick (back-compat) or a list of picks.
For each pick it builds a variant, scores it, picks the highest-scoring as winner,
persists losers as off-spine lineage nodes.

Note: Phase 5c uses a sequential for-loop over picks, not asyncio.gather. True
parallel execution via gather triggers CancelledError under TestClient's portal
lifecycle. Real wall-clock parallelism happens inside real_eval_fn (Phase 5b).
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import init_schema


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
        agent_id="solo_generic", archetype="solo",
        task_description="t",
        blocks=[Block(id="block0", name="g", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_engine_handles_list_of_picks(conn):
    """When meta_select_fn returns a list of K=3 picks, engine builds + scores all."""
    spec = _spec()
    cfg = LoopConfig(
        agent=AgentVersion(id="L1-root", spec=spec, score=0.0, layer=0),
        eval_batch=[{"input": "a"}],
        rubric={"criteria": [{"name": "x", "description": "y", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=1, plateau_patience=1),
    )

    async def fake_eval(s, batch):
        # Score depends on the prompt suffix so different variants get different scores
        last = s.blocks[0].prompt[-1] if s.blocks[0].prompt else ""
        score = {"1": 0.5, "2": 0.7, "3": 0.6}.get(last, 0.4)
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick_list(**kwargs):
        return [
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.1, rationale="a"),
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.05, rationale="b"),
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.02, rationale="c"),
        ]

    apply_count = 0
    async def fake_apply(agent, pick, failure_examples, rubric):
        nonlocal apply_count
        apply_count += 1
        new_spec = agent.spec.with_block("block0", prompt="p" + str(apply_count))
        return AgentVersion(id=f"v{apply_count}", spec=new_spec, score=0.0, layer=0)

    await run_loop(
        cfg,
        eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick_list, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L1",
    )
    # All 3 picks were applied
    assert apply_count == 3


@pytest.mark.asyncio
async def test_engine_back_compat_single_pick(conn):
    """When meta_select_fn returns a single StrategyPick, engine still works."""
    spec = _spec()
    cfg = LoopConfig(
        agent=AgentVersion(id="L2-root", spec=spec, score=0.0, layer=0),
        eval_batch=[{"input": "a"}],
        rubric={"criteria": [{"name": "x", "description": "y", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=1, plateau_patience=1),
    )

    async def fake_eval(s, batch):
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=0.6) for r in batch], 0.6

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick_single(**kwargs):
        return StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.1, rationale="solo")

    apply_count = 0
    async def fake_apply(agent, pick, failure_examples, rubric):
        nonlocal apply_count
        apply_count += 1
        new_spec = agent.spec.with_block("block0", prompt="updated")
        return AgentVersion(id=f"v{apply_count}", spec=new_spec, score=0.0, layer=0)

    await run_loop(
        cfg,
        eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick_single, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L2",
    )
    # Single pick → 1 apply call (back-compat)
    assert apply_count == 1


@pytest.mark.asyncio
async def test_engine_picks_best_winner_from_K(conn):
    """When 3 variants score [0.5, 0.7, 0.6], engine accepts the 0.7 variant as new spine."""
    spec = _spec()
    cfg = LoopConfig(
        agent=AgentVersion(id="L3-root", spec=spec, score=0.0, layer=0),
        eval_batch=[{"input": "a"}],
        rubric={"criteria": [{"name": "x", "description": "y", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=1, plateau_patience=1),
        accept_threshold=0.0,
    )

    async def fake_eval(s, batch):
        last = s.blocks[0].prompt[-1] if s.blocks[0].prompt else ""
        score = {"1": 0.5, "2": 0.7, "3": 0.6}.get(last, 0.4)  # baseline = 0.4
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick_list(**kwargs):
        return [
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.1, rationale="1"),
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.2, rationale="2"),
            StrategyPick(strategy="prompt-rewrite", target="block0", expected_gain=0.15, rationale="3"),
        ]

    apply_count = 0
    async def fake_apply(agent, pick, failure_examples, rubric):
        nonlocal apply_count
        apply_count += 1
        new_spec = agent.spec.with_block("block0", prompt="p" + str(apply_count))
        return AgentVersion(id=f"v{apply_count}", spec=new_spec, score=0.0, layer=0)

    await run_loop(
        cfg,
        eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick_list, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L3",
    )

    rows = conn.execute(
        "SELECT id, score, accepted, layer FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        ("L3",),
    ).fetchall()
    accepted_post_baseline = [r for r in rows if r["accepted"] and r["layer"] >= 1]
    assert len(accepted_post_baseline) == 1, (
        f"expected 1 accepted variant, got {len(accepted_post_baseline)}"
    )
    # Winner is v2 (score 0.7)
    assert accepted_post_baseline[0]["id"] == "v2"
    assert accepted_post_baseline[0]["score"] == pytest.approx(0.7)
