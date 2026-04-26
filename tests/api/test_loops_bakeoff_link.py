"""Verify that POST /api/loops accepts a bakeoff_id and that loops can be
filtered by that field. Both are required by the new unified wizard."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    db = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    monkeypatch.setenv("ESCALON_USE_MOCK_PIPELINE", "1")
    from escalon.api.main import app
    return TestClient(app)


def test_create_loop_accepts_bakeoff_id(client: TestClient) -> None:
    body = {
        "task_description": "test task",
        "name": "smoke",
        "bakeoff_id": "bakeoff-test-12ab",
        "models": {"executor": "openrouter/anthropic/claude-haiku-4.5", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"},
    }
    res = client.post("/api/loops", json=body)
    assert res.status_code == 200, res.text
    loop_id = res.json()["loop_id"]
    assert isinstance(loop_id, str) and len(loop_id) == 32

    listing = client.get(f"/api/loops?bakeoff_id=bakeoff-test-12ab")
    assert listing.status_code == 200, listing.text
    ids = [r["id"] for r in listing.json()["loops"]]
    assert loop_id in ids


def test_list_loops_filter_by_bakeoff_excludes_others(client: TestClient) -> None:
    base_body = {"task_description": "t", "models": {"executor": "openrouter/anthropic/claude-haiku-4.5", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"}}
    a = client.post("/api/loops", json={**base_body, "bakeoff_id": "bakeoff-A"}).json()["loop_id"]
    b = client.post("/api/loops", json={**base_body, "bakeoff_id": "bakeoff-B"}).json()["loop_id"]

    listing_a = client.get("/api/loops?bakeoff_id=bakeoff-A").json()["loops"]
    ids_a = {r["id"] for r in listing_a}
    assert a in ids_a
    assert b not in ids_a
