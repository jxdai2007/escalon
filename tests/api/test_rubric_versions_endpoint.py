"""GET /api/loops/{id}/rubric/versions returns the immutable rubric history.
Spec §4.11 (Rubric rail) and §4.12."""

from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "rubrics.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    from escalon.api.main import app
    return TestClient(app)


def _seed_loop(loop_id: str) -> None:
    """Insert a minimal loops row — mirrors test_blocks_endpoint.py pattern."""
    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    import sqlite3
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    from escalon.loop.storage import init_schema
    init_schema(conn)
    conn.execute(
        """INSERT INTO loops (id, agent_id, mode, budget_json, continues_from_loop_id, agent_spec_json)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (loop_id, "test-agent", "optimize", "{}", None, json.dumps({"name": "t", "blocks": [], "version_id": "v0"})),
    )
    conn.close()


def _seed_rubric_version(
    loop_id: str,
    version_id: str,
    parent_version_id: str | None,
    layer_introduced: int,
    criteria: list[tuple[str, str, float]],
    generated_from: str,
    council_drift_summary: dict | None = None,
) -> None:
    """Insert a rubric_versions row using insert_rubric_version from storage."""
    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    import sqlite3
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    from escalon.loop.storage import init_schema, insert_rubric_version
    init_schema(conn)
    criteria_json = json.dumps(
        [{"name": n, "description": d, "weight": w} for n, d, w in criteria]
    )
    drift_json = json.dumps(council_drift_summary) if council_drift_summary is not None else None
    insert_rubric_version(
        conn,
        version_id=version_id,
        loop_id=loop_id,
        parent_version_id=parent_version_id,
        layer_introduced=layer_introduced,
        criteria_json=criteria_json,
        generated_from=generated_from,
        council_drift_summary_json=drift_json,
    )
    conn.close()


def test_versions_ordered_by_creation(client):
    _seed_loop("loop-1")
    _seed_rubric_version(
        loop_id="loop-1", version_id="v0",
        parent_version_id=None, layer_introduced=0,
        criteria=[("clarity", "is it clear", 1.0)],
        generated_from="initial",
    )
    _seed_rubric_version(
        loop_id="loop-1", version_id="v1",
        parent_version_id="v0", layer_introduced=2,
        criteria=[
            ("clarity", "tight, no fluff", 0.6),
            ("surprise", "ending should subvert", 0.4),
        ],
        generated_from="evolve_gentle",
        council_drift_summary={"surprise": 0.7},
    )

    res = client.get("/api/loops/loop-1/rubric/versions")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    versions = body["versions"]
    assert [v["id"] for v in versions] == ["v0", "v1"]
    assert versions[0]["criteria"] == [
        {"name": "clarity", "description": "is it clear", "weight": 1.0},
    ]
    assert versions[1]["parent_version_id"] == "v0"
    assert versions[1]["generated_from"] == "evolve_gentle"
    assert versions[1]["council_drift_summary"] == {"surprise": 0.7}
    assert versions[1]["layer_introduced"] == 2


def test_versions_404_when_loop_missing(client):
    res = client.get("/api/loops/none/rubric/versions")
    assert res.status_code == 404


def test_versions_empty_when_no_evolutions(client):
    _seed_loop("loop-2")
    res = client.get("/api/loops/loop-2/rubric/versions")
    assert res.status_code == 200
    assert res.json() == {"loop_id": "loop-2", "versions": []}
