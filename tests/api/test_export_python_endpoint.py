"""GET /api/loops/{loop_id}/export.py — spec §5.1."""
from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.loop.storage import init_schema, insert_loop, insert_lineage_node


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """Shared DB path for all fixtures in a test."""
    db = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return db


@pytest.fixture
def client(db_path):
    from escalon.api.main import app
    return TestClient(app)


@pytest.fixture
def loop_with_winner_spec(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    spec = {
        "agent_id": "humor_v3",
        "archetype": "solo",
        "task_description": "write dark-humor jokes",
        "blocks": [{"id": "draft", "name": "draft", "prompt": "Topic: {input}\nWrite a joke.",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 256, "temperature": 0.7, "meta": {}}],
        "tools": [],
        "meta": {},
    }
    insert_loop(
        conn,
        loop_id="loop-winner",
        agent_id="humor_v3",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
        agent_spec_json=json.dumps(spec),
    )
    insert_lineage_node(
        conn,
        loop_id="loop-winner",
        node_id="node-base",
        parent_id=None,
        version_json="{}",
        score=0.55,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=1,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
    )
    insert_lineage_node(
        conn,
        loop_id="loop-winner",
        node_id="node-best",
        parent_id="node-base",
        version_json="{}",
        score=0.696,
        delta_from_parent=0.146,
        strategy="prompt_rewrite",
        target="draft",
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=1,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
    )
    conn.close()
    return "loop-winner"


def test_export_py_returns_python_text(client: TestClient, loop_with_winner_spec):
    res = client.get(f"/api/loops/{loop_with_winner_spec}/export.py")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/x-python")
    assert "attachment" in res.headers.get("content-disposition", "")
    body = res.text
    assert "SPEC = {" in body
    assert "async def run" in body
    compile(body, "agent.py", "exec")  # is valid Python


def test_export_py_404_when_loop_missing(client: TestClient):
    res = client.get("/api/loops/no-such/export.py")
    assert res.status_code == 404
