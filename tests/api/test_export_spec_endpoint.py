"""GET /api/loops/{loop_id}/spec.json — agent export spec §5.2."""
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
def loop_with_spec(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    spec = {
        "agent_id": "test_agent",
        "archetype": "solo",
        "task_description": "test task",
        "blocks": [{"id": "draft", "name": "draft", "prompt": "p",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 256, "temperature": 0.0, "meta": {}}],
        "tools": [],
        "meta": {},
    }
    insert_loop(
        conn,
        loop_id="loop-with-spec",
        agent_id="test_agent",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
        agent_spec_json=json.dumps(spec),
    )
    conn.close()
    return "loop-with-spec"


@pytest.fixture
def loop_without_spec(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(
        conn,
        loop_id="loop-no-spec",
        agent_id="test_agent",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
        agent_spec_json=None,
    )
    conn.close()
    return "loop-no-spec"


def test_spec_json_returns_agent_spec_dict(client: TestClient, loop_with_spec):
    """Fixture: a loop with non-null agent_spec_json populated."""
    res = client.get(f"/api/loops/{loop_with_spec}/spec.json")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    body = res.json()
    assert "agent_id" in body
    assert "blocks" in body
    assert isinstance(body["blocks"], list)


def test_spec_json_404_when_loop_missing(client: TestClient):
    res = client.get("/api/loops/no-such-loop/spec.json")
    assert res.status_code == 404


def test_spec_json_404_when_no_spec_yet(client: TestClient, loop_without_spec):
    res = client.get(f"/api/loops/{loop_without_spec}/spec.json")
    assert res.status_code == 404
