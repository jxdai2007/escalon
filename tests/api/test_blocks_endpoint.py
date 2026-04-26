"""GET /api/loops/{id}/blocks returns the block ids declared in the loop's
AgentSpec. Spec §4.11 (LoopViewer dynamic block list) and §4.12."""

from __future__ import annotations

import json
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "blocks.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    from escalon.api.main import app
    return TestClient(app)


def _seed_loop(loop_id: str, blocks: list[dict]) -> None:
    spec = {"name": "t", "blocks": blocks, "version_id": "v0"}
    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    from escalon.loop.storage import init_schema
    init_schema(conn)
    conn.execute(
        """INSERT INTO loops (id, agent_id, mode, budget_json, continues_from_loop_id, agent_spec_json)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (loop_id, "test-agent", "optimize", "{}", None, json.dumps(spec)),
    )
    conn.close()


def test_blocks_returns_ids_from_agent_spec(client):
    _seed_loop("loop-1", blocks=[
        {"id": "stylist", "prompt": "..."},
        {"id": "punchline", "prompt": "..."},
    ])
    res = client.get("/api/loops/loop-1/blocks")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    assert body["blocks"] == [
        {"id": "stylist"},
        {"id": "punchline"},
    ]


def test_blocks_404_when_loop_missing(client):
    res = client.get("/api/loops/nonexistent/blocks")
    assert res.status_code == 404


def test_blocks_empty_list_when_spec_has_no_blocks(client):
    _seed_loop("loop-2", blocks=[])
    res = client.get("/api/loops/loop-2/blocks")
    assert res.status_code == 200
    assert res.json() == {"loop_id": "loop-2", "blocks": []}
