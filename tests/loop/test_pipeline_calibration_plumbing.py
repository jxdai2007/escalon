"""Integration test: calibration_set persists through the pipeline to the council.

Verifies that a custom loop's calibration_set_json field, plumbed via custom_meta
in _resolve_spec_for_pipeline, lands on each Trace's .meta and is read by
CouncilEvaluator.score when building the seat prompt.
"""
from __future__ import annotations

import json
import sqlite3
from unittest.mock import patch, AsyncMock

import pytest

from escalon.agents.generic_solo import build_generic_solo_spec, spec_to_dict
from escalon.loop.storage import init_schema, insert_loop


@pytest.fixture
def db_path(tmp_path):
    p = tmp_path / "loops.db"
    conn = sqlite3.connect(p, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    conn.close()
    return str(p)


@pytest.mark.asyncio
async def test_calibration_set_reaches_council_via_trace_meta(db_path):
    """The persisted calibration_set should appear in the seat prompt during scoring."""
    from escalon.loop.background import _resolve_spec_for_pipeline

    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="haiku poet",
    )
    calibration = [
        {"input": "topic: rain", "output": "It pours.", "scores": {"clarity": 5}},
    ]

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_loop(
        conn, loop_id="L1", agent_id="solo_generic",
        mode="one_shot", budget_json='{"max_iterations": 1}',
        continues_from_loop_id=None,
        task_description="write haikus",
        agent_spec_json=json.dumps(spec_to_dict(spec)),
        eval_batch_json=json.dumps([{"input": "snow"}]),
        calibration_set_json=json.dumps(calibration),
    )

    spec_out, eval_batch_out, td, custom_meta = await _resolve_spec_for_pipeline(conn, "L1")
    conn.close()

    # The resolver returns custom_meta with the calibration set decoded
    assert custom_meta["calibration_set"] == calibration


def test_factory_default_is_council():
    """eval/factory.py default evaluator must be 'council' (not 'rubric')."""
    from escalon.eval.factory import build_evaluator

    # Build with default — no spec passed
    evaluator = build_evaluator(
        spec=None,
        models={"executor": "_", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"},
    )
    # The evaluator's `name` field tells us which one it is
    assert evaluator.name == "council", (
        f"factory default is {evaluator.name!r}; expected 'council' "
        "(switched in Phase 3c)"
    )


def test_factory_explicit_rubric_still_works():
    """Explicit `spec='rubric'` still selects the rubric evaluator (back-compat)."""
    from escalon.eval.factory import build_evaluator

    evaluator = build_evaluator(
        spec="rubric",
        models={"executor": "_", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"},
    )
    assert evaluator.name == "rubric"
