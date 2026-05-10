"""Shared fixtures for escalon CLI tests."""

from __future__ import annotations

import pytest


@pytest.fixture
def stub_engine_run_loop(monkeypatch):
    """Patch run_loop to emit fake events through the passed emitter, return a winner."""
    calls = []

    async def _fake_run_loop(
        cfg,
        *,
        eval_fn,
        diagnose_fn,
        meta_select_fn,
        apply_strategy_fn,
        emitter=None,
        conn=None,
        **kw,
    ):
        calls.append({"cfg": cfg})
        if emitter is not None:
            emitter.emit("baseline_scored", {"score": 0.55, "noise_sigma": 0.03, "per_criterion": {}})
            emitter.emit("diagnosis_done", {"failure_modes": [], "block_blame": [], "root_cause": "demo"})
            emitter.emit("strategy_picked", {"strategy": "prompt-rewrite", "target": "block0"})
            emitter.emit("variant_scored", {"version_id": "cli-humor-root+", "score": 0.70, "delta": 0.15, "per_criterion": {}})

        from escalon.loop.config import AgentVersion, LoopResult
        winner = AgentVersion(id=f"{cfg.agent.id}+", spec=cfg.agent.spec, score=0.70, layer=1)
        return LoopResult(
            loop_id="cli-test",
            current_best=winner,
            iterations=1,
            total_cost_usd=0.0,
            halt_reason="budget_iter",
        )

    import escalon.loop.engine as engine_mod
    monkeypatch.setattr(engine_mod, "run_loop", _fake_run_loop)
    return calls
