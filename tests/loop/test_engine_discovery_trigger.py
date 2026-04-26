"""Engine D2 discovery triggers — Phase 9 Task 10."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import (
    BlockBlame, Diagnosis, FailureMode, StrategyPick, StrategyProposal,
)
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import init_schema, load_strategy_proposals


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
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
async def test_nth_layer_trigger_fires_at_correct_layer(conn, monkeypatch):
    """Discovery fires at layer 2 with discovery_interval_layers=2."""
    monkeypatch.setenv("ESCALON_DISCOVERY_ENABLED", "1")

    calls = []
    async def fake_discover(**kwargs):
        calls.append({"trigger": kwargs.get("trigger")})
        return [StrategyProposal(
            proposal_id="px", name="rotate_anchors",
            description="d", source_urls=[], authority_score=0.7,
            estimated_effort="composed", pseudocode="...", status="pending",
        )]

    import escalon.loop.discover as discover_mod
    monkeypatch.setattr(discover_mod, "discover", fake_discover)

    # Improving eval so variants accept and lineage advances
    apply_n = [0]
    async def fake_eval(s, batch):
        score = 0.5 + 0.05 * len(s.blocks[0].prompt)
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=score) for r in batch], score
    async def fake_diag(a, t):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")
    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0", expected_gain=0.1, rationale="r")
    async def fake_apply(a, p, fe, r):
        apply_n[0] += 1
        ns = a.spec.with_block("b0", prompt=a.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{apply_n[0]}", spec=ns, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"], mode="one_shot",
        budget=Budget(max_iterations=4, discovery_interval_layers=2),
        accept_threshold=0.0,
    )
    await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diag,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L_disc",
    )

    nth_calls = [c for c in calls if c["trigger"] == "nth_layer"]
    assert len(nth_calls) >= 1, f"expected nth_layer call, got {calls}"

    # proposal persisted with auto_injected status (since composed)
    rows = load_strategy_proposals(conn, loop_id="L_disc")
    assert len(rows) >= 1
    assert rows[0]["status"] == "auto_injected"


@pytest.mark.asyncio
async def test_plateau_trigger_fires(conn, monkeypatch):
    """Plateau fires with trigger='plateau' and persists pending proposals."""
    monkeypatch.setenv("ESCALON_DISCOVERY_ENABLED", "1")

    calls = []
    async def fake_discover(**kwargs):
        calls.append({"trigger": kwargs.get("trigger")})
        return [StrategyProposal(
            proposal_id="pp", name="anchor_diversity", description="d",
            source_urls=[], authority_score=0.6, estimated_effort="atomic",
            pseudocode="...", status="pending",
        )]

    import escalon.loop.discover as discover_mod
    monkeypatch.setattr(discover_mod, "discover", fake_discover)

    async def fake_eval(s, batch):
        # Score equals baseline -> variants always rejected -> plateau
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=0.4) for r in batch], 0.4
    async def fake_diag(a, t):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="stuck")
    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0", expected_gain=0.1, rationale="r")
    apply_n = [0]
    async def fake_apply(a, p, fe, r):
        apply_n[0] += 1
        ns = a.spec.with_block("b0", prompt=a.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{apply_n[0]}", spec=ns, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"], mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
        accept_threshold=0.0,
    )
    await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diag,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L_plat",
    )

    plateau_calls = [c for c in calls if c["trigger"] == "plateau"]
    assert len(plateau_calls) >= 1

    # plateau-trigger proposals stored as pending (atomic stays pending)
    rows = load_strategy_proposals(conn, loop_id="L_plat", status="pending")
    assert len(rows) >= 1


@pytest.mark.asyncio
async def test_discovery_disabled_when_env_unset(conn, monkeypatch):
    """No ESCALON_DISCOVERY_ENABLED env -> no discovery calls."""
    monkeypatch.delenv("ESCALON_DISCOVERY_ENABLED", raising=False)

    calls = []
    async def fake_discover(**kwargs):
        calls.append(kwargs.get("trigger"))
        return []

    import escalon.loop.discover as discover_mod
    monkeypatch.setattr(discover_mod, "discover", fake_discover)

    async def fake_eval(s, batch):
        score = 0.5 + 0.05 * len(s.blocks[0].prompt)
        return [Trace(agent_id=s.agent_id, input=r, final_output="x", score=score) for r in batch], score
    async def fake_diag(a, t):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")
    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0", expected_gain=0.1, rationale="r")
    apply_n = [0]
    async def fake_apply(a, p, fe, r):
        apply_n[0] += 1
        ns = a.spec.with_block("b0", prompt=a.spec.blocks[0].prompt + "+")
        return AgentVersion(id=f"v{apply_n[0]}", spec=ns, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="root", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"], mode="one_shot",
        budget=Budget(max_iterations=3, discovery_interval_layers=1),
        accept_threshold=0.0,
    )
    await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diag,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn, loop_id="L_off",
    )
    assert calls == []
