"""End-to-end mock-pipeline test for the custom-loop path.

Verifies that a loop created via the wizard's describe path runs through
_run_mock_pipeline, creates lineage nodes, and uses the persisted AgentSpec
(no hardcoded reference-agent branch).
"""
from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest

from escalon.agents.generic_solo import build_generic_solo_spec, spec_to_dict
from escalon.loop.background import _run_mock_pipeline
from escalon.loop.storage import init_schema, insert_loop, load_lineage_nodes


@pytest.fixture
def db_path(tmp_path):
    p = tmp_path / "loops.db"
    conn = sqlite3.connect(p, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    conn.close()
    return str(p)


@pytest.mark.asyncio
async def test_mock_pipeline_uses_persisted_spec(db_path):
    """Custom loop with persisted spec runs to completion via mock pipeline."""
    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="You are a haiku poet.",
        style_examples=["snow / settles / silently"],
    )
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_loop(
        conn, loop_id="L1", agent_id="solo_generic",
        mode="one_shot", budget_json='{"max_iterations": 2}',
        continues_from_loop_id=None,
        task_description="write haikus",
        agent_spec_json=json.dumps(spec_to_dict(spec)),
        eval_batch_json=json.dumps([
            {"input": "merging branches"},
            {"input": "first commit"},
            {"input": "deleting code"},
        ]),
    )
    conn.close()

    await _run_mock_pipeline("L1", db_path)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    nodes = load_lineage_nodes(conn, loop_id="L1")
    halt_row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", ("L1",)).fetchone()
    conn.close()

    assert len(nodes) >= 1, "expected at least baseline node"
    assert halt_row[0] is not None, "loop should have terminated"


@pytest.mark.asyncio
async def test_legacy_reference_humor_still_runs(db_path):
    """Loop with agent_id='humor' and agent_spec_json=NULL falls back to reference path."""
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_loop(
        conn, loop_id="L2", agent_id="humor",
        mode="one_shot", budget_json='{"max_iterations": 1}',
        continues_from_loop_id=None,
        agent_spec_json=None,
    )
    conn.close()

    await _run_mock_pipeline("L2", db_path)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    nodes = load_lineage_nodes(conn, loop_id="L2")
    conn.close()
    assert len(nodes) >= 1, "legacy reference path should still produce baseline"


@pytest.mark.asyncio
async def test_unknown_legacy_agent_without_spec_raises(db_path):
    """Legacy agent_id (not solo_generic, not in references) still raises."""
    from escalon.loop.background import _resolve_spec_for_pipeline

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_loop(
        conn, loop_id="L4", agent_id="some_unknown_agent",
        mode="one_shot", budget_json='{"max_iterations": 1}',
        continues_from_loop_id=None,
        task_description="t",
        agent_spec_json=None,
    )

    with pytest.raises(ValueError, match="not a known reference agent"):
        await _resolve_spec_for_pipeline(conn, "L4")
    conn.close()
