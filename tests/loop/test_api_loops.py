"""Tests for /api/loops REST endpoints. Spec §9."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_create_loop_returns_loop_id(client):
    resp = client.post("/api/loops", json={
        "agent": {
            "id": "v0",
            "spec": {
                "agent_id": "t", "archetype": "solo", "task_description": "t",
                "blocks": [{"id": "b0", "name": "n", "prompt": "p", "model": "m",
                            "max_tokens": 1024, "temperature": 0.0, "meta": {}}],
                "tools": [], "meta": {},
            },
            "score": 0.0, "layer": 0,
        },
        "eval_batch": [{"input": "x"}],
        "rubric": {"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {"max_iterations": 1, "plateau_patience": None},
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "loop_id" in body


def test_get_tree_404_unknown_loop(client):
    resp = client.get("/api/loops/not-a-real-id/tree")
    assert resp.status_code == 404
