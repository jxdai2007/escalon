"""Tests for real_pipeline assembler. Spec §5."""

from __future__ import annotations

from escalon.loop.cost_meter import CostMeter


def test_build_real_pipeline_returns_4_fns():
    from escalon.loop.real_pipeline import build_real_pipeline
    cm = CostMeter()
    pipeline = build_real_pipeline(agent_id="humor", rubric_obj=None, cost_meter=cm)
    for key in ("eval_fn", "diagnose_fn", "meta_select_fn", "apply_strategy_fn"):
        assert key in pipeline, f"missing {key}"
        assert callable(pipeline[key]), f"{key} is not callable"


def test_build_real_pipeline_for_all_3_agents():
    from escalon.loop.real_pipeline import build_real_pipeline
    for agent_id in ("humor", "coder", "rag"):
        pipeline = build_real_pipeline(agent_id=agent_id, rubric_obj=None, cost_meter=CostMeter())
        assert pipeline["eval_fn"] is not None
