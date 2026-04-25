"""Tests for reference-agents + datasets/match endpoints. Spec §7.2."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from gamma.api.reference_agents import router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_list_reference_agents_returns_three():
    r = client.get("/api/reference-agents")
    assert r.status_code == 200
    agents = r.json()["agents"]
    ids = {a["agent_id"] for a in agents}
    assert ids == {"humor", "coder", "rag"}
    for a in agents:
        assert "archetype" in a
        assert "task_description" in a
        assert isinstance(a["default_eval_batch"], list)


def test_match_datasets_humor_task_returns_newyorker():
    r = client.get("/api/datasets/match", params={"task": "humor caption generation"})
    assert r.status_code == 200
    matches = r.json()["matches"]
    assert any(m["dataset_id"].startswith("newyorker") for m in matches)
    assert all(0 <= m["confidence"] <= 1 for m in matches)


def test_match_datasets_coding_task_returns_humaneval():
    r = client.get("/api/datasets/match", params={"task": "python code generation"})
    assert r.status_code == 200
    matches = r.json()["matches"]
    assert any("humaneval" in m["dataset_id"].lower() for m in matches)


def test_match_datasets_unknown_task_returns_empty():
    r = client.get("/api/datasets/match", params={"task": "unmatched-gibberish-xyzzy"})
    assert r.status_code == 200
    assert r.json()["matches"] == []


def test_match_datasets_sorted_by_confidence():
    r = client.get("/api/datasets/match", params={"task": "answer questions from wikipedia"})
    assert r.status_code == 200
    matches = r.json()["matches"]
    if len(matches) >= 2:
        assert matches[0]["confidence"] >= matches[1]["confidence"]


def test_match_datasets_rejects_short_task():
    r = client.get("/api/datasets/match", params={"task": "ab"})
    assert r.status_code == 422
