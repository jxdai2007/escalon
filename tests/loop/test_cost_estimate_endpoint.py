"""Tests for POST /api/loops/estimate-cost. Spec §10."""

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


def test_estimate_cost_returns_ranges(client):
    cfg = {
        "agent": {
            "id": "v0",
            "spec": {"agent_id": "humor", "archetype": "solo", "task_description": "t",
                     "blocks": [{"id": "b0", "name": "n", "prompt": "p", "model": "m",
                                 "max_tokens": 1024, "temperature": 0.0, "meta": {}}],
                     "tools": [], "meta": {}},
            "score": 0.0, "layer": 0, "arch_profile": None,
        },
        "eval_batch": [{"input": "x"}],
        "rubric": {"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {"max_iterations": 10, "max_cost_usd": None,
                   "max_wall_seconds": None, "plateau_patience": None},
    }
    resp = client.post("/api/loops/estimate-cost", json=cfg)
    assert resp.status_code == 200
    body = resp.json()
    assert "low" in body and "expected" in body and "high" in body and "per_iter_mean" in body
    assert body["low"] < body["expected"] < body["high"]
    assert body["expected"] > 0


def test_estimate_cost_scales_with_iterations(client):
    cfg_base = {
        "agent": {
            "id": "v0",
            "spec": {"agent_id": "humor", "archetype": "solo", "task_description": "t",
                     "blocks": [{"id": "b0", "name": "n", "prompt": "p", "model": "m",
                                 "max_tokens": 1024, "temperature": 0.0, "meta": {}}],
                     "tools": [], "meta": {}},
            "score": 0.0, "layer": 0, "arch_profile": None,
        },
        "eval_batch": [{"input": "x"}],
        "rubric": {"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
    }
    cfg5 = {**cfg_base, "budget": {"max_iterations": 5, "max_cost_usd": None,
                                     "max_wall_seconds": None, "plateau_patience": None}}
    cfg20 = {**cfg_base, "budget": {"max_iterations": 20, "max_cost_usd": None,
                                      "max_wall_seconds": None, "plateau_patience": None}}
    e5 = client.post("/api/loops/estimate-cost", json=cfg5).json()["expected"]
    e20 = client.post("/api/loops/estimate-cost", json=cfg20).json()["expected"]
    assert e20 > e5
