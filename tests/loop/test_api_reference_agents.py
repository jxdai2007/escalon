"""Tests for /api/reference-agents endpoint. Spec §7.2."""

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


def test_list_reference_agents(client):
    resp = client.get("/api/reference-agents")
    assert resp.status_code == 200
    body = resp.json()
    assert "agents" in body
    assert len(body["agents"]) == 3
    ids = {a["id"] for a in body["agents"]}
    assert ids == {"humor", "coder", "rag"}


def test_reference_agents_have_required_fields(client):
    resp = client.get("/api/reference-agents")
    for a in resp.json()["agents"]:
        # Frontend-facing fields
        assert "id" in a
        assert "name" in a
        assert "archetype" in a
        assert "blocks" in a and isinstance(a["blocks"], list)
        assert "task_description" in a
        assert "dataset" in a
        assert "baseline_score" in a
        assert "has_ground_truth" in a
        assert "has_multi_hop" in a
        # Back-compat fields preserved
        assert "agent_id" in a
        assert "default_eval_batch" in a
