"""When agent_spec_json is null but task_description is set, pipeline runs spec inference at start."""
from __future__ import annotations

import json
import sqlite3
from unittest.mock import AsyncMock, patch

import pytest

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
async def test_pipeline_runs_inference_when_spec_missing(db_path):
    """Loop with agent_id=solo_generic + task_description but agent_spec_json=NULL
    triggers spec inference inline, persists the inferred spec, and runs the pipeline."""
    conn = sqlite3.connect(db_path, isolation_level=None)
    insert_loop(
        conn, loop_id="L1", agent_id="solo_generic",
        mode="one_shot", budget_json='{"max_iterations": 1}',
        continues_from_loop_id=None,
        task_description="write haikus about commits",
        agent_spec_json=None,
        eval_batch_json=json.dumps([{"input": "first commit"}]),
    )
    conn.close()

    canned = (
        '{"spec": {"block_prompt": "You are a haiku poet.", '
        '"model": "openrouter/anthropic/claude-sonnet-4-5", '
        '"max_tokens": 80, "temperature": 0.85, "task_description": "write haikus"}, '
        '"rubric": {"criteria": [{"name": "brevity", "description": "x", "weight": 1.0}]}, '
        '"calibration_seed_intermediates": []}'
    )

    with patch("escalon.eval.client.LLMClient.complete",
               new=AsyncMock(return_value=canned)):
        await _run_mock_pipeline("L1", db_path)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT agent_spec_json FROM loops WHERE id=?", ("L1",)).fetchone()
    nodes = load_lineage_nodes(conn, loop_id="L1")
    conn.close()

    assert row[0] is not None, "expected inferred spec to be persisted to loops.agent_spec_json"
    persisted = json.loads(row[0])
    assert persisted["agent_id"] == "solo_generic"
    assert persisted["blocks"][0]["prompt"] == "You are a haiku poet."
    assert len(nodes) >= 1


@pytest.mark.asyncio
async def test_pipeline_uses_style_examples_in_inference(db_path):
    """Inference inline call should pass style_examples + bad_examples + values_text."""
    conn = sqlite3.connect(db_path, isolation_level=None)
    insert_loop(
        conn, loop_id="L2", agent_id="solo_generic",
        mode="one_shot", budget_json='{"max_iterations": 1}',
        continues_from_loop_id=None,
        task_description="dark humor jokes",
        agent_spec_json=None,
        eval_batch_json=json.dumps([{"input": "monday"}]),
        style_examples_json=json.dumps(["good joke 1"]),
        bad_examples_json=json.dumps(["bad joke 1"]),
        values_text="brevity",
    )
    conn.close()

    captured_messages: list[list[dict[str, str]]] = []

    async def fake_complete(model, messages, **kw):
        captured_messages.append(messages)
        return (
            '{"spec": {"block_prompt": "p", "model": "m", "max_tokens": 80, '
            '"temperature": 0.7, "task_description": "t"}, '
            '"rubric": {"criteria": [{"name": "a", "description": "x", "weight": 1.0}]}, '
            '"calibration_seed_intermediates": []}'
        )

    with patch("escalon.eval.client.LLMClient.complete",
               new=AsyncMock(side_effect=fake_complete)):
        await _run_mock_pipeline("L2", db_path)

    assert captured_messages, "inference LLM call should have happened"
    full_prompt = "\n".join(m["content"] for m in captured_messages[0])
    assert "good joke 1" in full_prompt
    assert "bad joke 1" in full_prompt
    assert "brevity" in full_prompt
