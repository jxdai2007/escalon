"""E2E: POST /api/loops with describe path → /start → wait for mock pipeline → assert lineage.

This is the Phase 1 gate test for escalon v2 T1.1 must-ship. When it passes, the
agent-agnostic custom describe-path is fully runnable end-to-end through the
mock pipeline (no real LLM keys required).
"""
from __future__ import annotations

import os
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    monkeypatch.setenv("ESCALON_USE_MOCK_PIPELINE", "1")
    from escalon.api.main import app
    return TestClient(app)


def _wait_for_halt(client, loop_id, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        listing = client.get("/api/loops").json()
        found = next((l for l in listing["loops"] if l["id"] == loop_id), None)
        if found and found["status"] != "running":
            return found
        time.sleep(0.1)
    raise TimeoutError(f"loop {loop_id} did not halt in {timeout}s")


def test_describe_path_e2e(client):
    """Phase 1 gate: full custom-path lifecycle through mock pipeline."""
    body = {
        "name": "haiku-loop",
        "agent_archetype": "solo",
        "task_description": "write haikus about code",
        "source": {
            "kind": "describe",
            "description": "an agent that writes haikus about software",
            "block_prompt": (
                "You are a haiku poet who writes about software engineering. "
                "Output exactly three lines, no preamble, no quotes."
            ),
        },
        "eval_source": {
            "kind": "manual",
            "rows": [
                {"input": "merging long-lived branch"},
                {"input": "first commit on a new repo"},
                {"input": "deleting unused dependency"},
            ],
        },
        "strategies": ["prompt_rewrite"],
        "style_examples": ["snow / settles / silently"],
        "budget": {"usd_cap": 1.0, "max_iters": 2, "parallel": 1},
    }
    resp = client.post("/api/loops", json=body)
    assert resp.status_code == 200, resp.text
    loop_id = resp.json()["loop_id"]

    start = client.post(f"/api/loops/{loop_id}/start")
    assert start.status_code == 200, start.text

    found = _wait_for_halt(client, loop_id)
    assert found["agent_archetype"] == "solo"
    assert found["status"] in ("halted", "plateau")
    assert found["name"] == "haiku-loop"

    tree = client.get(f"/api/loops/{loop_id}/tree").json()
    assert len(tree["nodes"]) >= 1, "expected at least baseline node in lineage tree"
    baseline = tree["nodes"][0]
    assert baseline["score"] > 0, "baseline node should have a score"


def test_describe_path_persists_calibration_and_style(client):
    """Verify the describe-path persists ALL v2 fields through the API."""
    import sqlite3
    import json

    body = {
        "name": "x",
        "agent_archetype": "solo",
        "task_description": "t",
        "source": {
            "kind": "describe", "description": "test",
            "block_prompt": "be terse.",
        },
        "eval_source": {"kind": "manual", "rows": [{"input": "a"}]},
        "strategies": ["prompt_rewrite", "self_refine"],
        "style_examples": ["good"],
        "bad_examples": ["bad"],
        "values_text": "specificity, terseness",
        "calibration_set": [
            {"input": "i", "output": "o", "scores": {"terseness": 5}},
        ],
        "budget": {"usd_cap": 1.0, "max_iters": 1, "parallel": 1},
    }
    resp = client.post("/api/loops", json=body)
    assert resp.status_code == 200
    loop_id = resp.json()["loop_id"]

    conn = sqlite3.connect(os.environ["ESCALON_DB_PATH"])
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM loops WHERE id=?", (loop_id,)).fetchone()
    conn.close()

    assert row["agent_id"] == "solo_generic"
    assert json.loads(row["style_examples_json"]) == ["good"]
    assert json.loads(row["bad_examples_json"]) == ["bad"]
    assert row["values_text"] == "specificity, terseness"
    assert json.loads(row["calibration_set_json"])[0]["scores"]["terseness"] == 5
    assert json.loads(row["strategies_json"]) == ["prompt_rewrite", "self_refine"]
