"""End-to-end: engine runs, REST reads back tree + result cleanly."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.main import create_app
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import init_schema


@pytest.mark.asyncio
async def test_full_pipeline_writes_tree_and_result(tmp_path, monkeypatch):
    db = tmp_path / "escalon.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    app = create_app()

    async def fake_eval(spec: AgentSpec, batch):
        score = 0.5 + 0.05 * len(spec.blocks[0].prompt)
        return [
            Trace(agent_id=spec.agent_id, input=r, final_output="o", score=score)
            for r in batch
        ], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_spec = agent.spec.with_block(
            "b0", prompt=agent.spec.blocks[0].prompt + "+",
        )
        return AgentVersion(
            id=f"v_{len(agent.spec.blocks[0].prompt)}",
            spec=new_spec, score=0.0, layer=0,
        )

    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    cfg = LoopConfig(
        agent=AgentVersion(
            id="v0",
            spec=AgentSpec(
                agent_id="test", archetype="solo", task_description="t",
                blocks=[Block(id="b0", name="n", prompt="p", model="m")],
            ),
            score=0.0, layer=0,
        ),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=3, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn,
    )
    conn.close()

    with TestClient(app) as client:
        tree_resp = client.get(f"/api/loops/{result.loop_id}/tree")
        assert tree_resp.status_code == 200
        nodes = tree_resp.json()["nodes"]
        assert len(nodes) >= 1
        result_resp = client.get(f"/api/loops/{result.loop_id}/result")
        assert result_resp.status_code == 200
