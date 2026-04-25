"""list_loops must report the right archetype for both legacy refs and custom loops + surface loop name."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "loops.db"
    monkeypatch.setenv("GAMMA_DB_PATH", str(db))
    monkeypatch.setenv("GAMMA_USE_MOCK_PIPELINE", "1")
    from gamma.api.main import app
    return TestClient(app)


def test_list_loops_reports_solo_for_custom(client):
    body = {
        "name": "haiku-loop",
        "agent_archetype": "solo",
        "task_description": "write haikus",
        "source": {
            "kind": "describe", "description": "an X agent",
            "block_prompt": "you are a haiku poet",
        },
        "eval_source": {"kind": "manual", "rows": [{"input": "spring"}]},
        "strategies": ["prompt_rewrite"],
        "budget": {"usd_cap": 1.0, "max_iters": 1, "parallel": 1},
    }
    resp = client.post("/api/loops", json=body)
    loop_id = resp.json()["loop_id"]

    listing = client.get("/api/loops").json()
    found = next(l for l in listing["loops"] if l["id"] == loop_id)
    assert found["agent_archetype"] == "solo"
    assert found["name"] == "haiku-loop"


def test_list_loops_reports_correct_archetype_for_refs(client):
    """Legacy reference agents still report their hardcoded archetypes."""
    cases = [
        ("humor", "solo"),
        ("coder", "multi-agent"),
        ("rag", "tool-heavy"),
    ]
    for agent_id, archetype in cases:
        body = {
            "name": agent_id,
            "agent_archetype": archetype,
            "task_description": "t",
            "source": {"kind": "reference", "agent_id": agent_id},
            "eval_source": {"kind": "dataset", "dataset_id": "x"},
            "strategies": [],
            "budget": {"usd_cap": 1.0, "max_iters": 1, "parallel": 1},
        }
        resp = client.post("/api/loops", json=body)
        assert resp.status_code == 200, resp.text
        loop_id = resp.json()["loop_id"]
        listing = client.get("/api/loops").json()
        found = next(l for l in listing["loops"] if l["id"] == loop_id)
        assert found["agent_archetype"] == archetype, (
            f"wrong archetype for {agent_id}: got {found['agent_archetype']!r}, "
            f"expected {archetype!r}"
        )
        assert found["name"] == agent_id


def test_list_loops_reads_archetype_from_spec_when_present(client):
    """Custom loop with archetype='multi-agent' in spec.archetype reports multi-agent
    even though the legacy id-map default would say 'solo'."""
    # Forge a row with agent_spec_json that has archetype="multi-agent"
    # (T1.1 inference always produces "solo", but the resolver should read
    # whatever archetype is in the spec, not hardcoded).
    import os
    import sqlite3 as _sql
    import json as _json

    body = {
        "name": "multi",
        "agent_archetype": "multi-agent",
        "task_description": "t",
        "source": {
            "kind": "describe", "description": "x",
            "block_prompt": "p",
        },
        "eval_source": {"kind": "manual", "rows": [{"input": "a"}]},
        "strategies": ["prompt_rewrite"],
        "budget": {"usd_cap": 1.0, "max_iters": 1, "parallel": 1},
    }
    resp = client.post("/api/loops", json=body)
    loop_id = resp.json()["loop_id"]

    # Patch the spec to mark it multi-agent
    conn = _sql.connect(os.environ["GAMMA_DB_PATH"], isolation_level=None)
    conn.row_factory = _sql.Row
    row = conn.execute("SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,)).fetchone()
    spec = _json.loads(row["agent_spec_json"])
    spec["archetype"] = "multi-agent"
    conn.execute("UPDATE loops SET agent_spec_json=? WHERE id=?",
                 (_json.dumps(spec), loop_id))
    conn.close()

    listing = client.get("/api/loops").json()
    found = next(l for l in listing["loops"] if l["id"] == loop_id)
    assert found["agent_archetype"] == "multi-agent"
