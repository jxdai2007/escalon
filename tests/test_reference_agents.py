"""Top-level smoke for reference-agents + datasets/match.

The detailed contract tests live in tests/loop/. This file just covers the
new POST /api/datasets/match shape used by the wizard.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from escalon.api.reference_agents import router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_match_datasets_post_returns_enriched_shape():
    r = client.post(
        "/api/datasets/match",
        json={"task_description": "humor caption generation"},
    )
    assert r.status_code == 200
    matches = r.json()["matches"]
    assert any(m["dataset_id"].startswith("newyorker") for m in matches)
    for m in matches:
        # Frontend-facing fields
        assert "size" in m and m["size"] > 0
        assert "similarity" in m and 0 <= m["similarity"] <= 1
        assert "description" in m
        assert "has_ground_truth" in m
        assert "example_input" in m
        assert "example_output" in m
        # Back-compat fields preserved
        assert m["n_samples"] == m["size"]
        assert m["confidence"] == m["similarity"]


def test_match_datasets_post_rejects_short_task():
    r = client.post("/api/datasets/match", json={"task_description": "ab"})
    assert r.status_code == 422


def test_match_datasets_get_still_works():
    r = client.get("/api/datasets/match", params={"task": "python code generation"})
    assert r.status_code == 200
    matches = r.json()["matches"]
    assert any("humaneval" in m["dataset_id"].lower() for m in matches)
