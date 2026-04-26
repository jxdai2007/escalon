"""End-to-end smoke: backend endpoints for dashboard wiring. Spec §13 MUST-SHIP."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    monkeypatch.setenv("ESCALON_USE_MOCK_PIPELINE", "1")
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_reference_agents_list(client):
    resp = client.get("/api/reference-agents")
    assert resp.status_code == 200
    assert len(resp.json()["agents"]) == 3


def test_datasets_match_humaneval(client):
    resp = client.get("/api/datasets/match", params={"task": "humaneval coding"})
    matches = resp.json()["matches"]
    assert any(m["dataset_id"] == "humaneval" for m in matches)


def test_create_list_start_tree_flow(client):
    cfg = {
        "agent": {
            "id": "v0-init",
            "spec": {
                "agent_id": "humor",
                "archetype": "solo",
                "task_description": "funny captions",
                "blocks": [
                    {"id": "b0", "name": "captioner", "prompt": "be funny",
                     "model": "haiku", "max_tokens": 1024, "temperature": 0.0, "meta": {}},
                ],
                "tools": [],
                "meta": {},
            },
            "score": 0.0, "layer": 0, "arch_profile": None,
        },
        "eval_batch": [{"input": f"cartoon-{i}"} for i in range(3)],
        "rubric": {"criteria": [{"name": "funny", "description": "is it funny", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {
            "max_iterations": 2,
            "max_cost_usd": None,
            "max_wall_seconds": None,
            "plateau_patience": None,
        },
    }

    # Create
    resp = client.post("/api/loops", json=cfg)
    assert resp.status_code == 200
    loop_id = resp.json()["loop_id"]

    # Start (mock pipeline)
    resp = client.post(f"/api/loops/{loop_id}/start")
    assert resp.status_code in (200, 202)
    assert resp.json()["started"] is True

    # Give the background task time to complete
    tree_resp = None
    for _ in range(90):
        time.sleep(0.3)
        tree_resp = client.get(f"/api/loops/{loop_id}/tree")
        if tree_resp.status_code == 200 and len(tree_resp.json().get("nodes", [])) >= 1:
            break

    # Tree populated
    assert tree_resp is not None
    assert tree_resp.status_code == 200
    nodes = tree_resp.json()["nodes"]
    assert len(nodes) >= 1
    assert nodes[0]["id"] is not None

    # List shows our loop
    list_resp = client.get("/api/loops")
    assert list_resp.status_code == 200
    ids = [lp["id"] for lp in list_resp.json()["loops"]]
    assert loop_id in ids

    # Node detail for root
    root_id = nodes[0]["id"]
    node_resp = client.get(f"/api/loops/{loop_id}/nodes/{root_id}")
    assert node_resp.status_code == 200
    assert node_resp.json()["id"] == root_id
