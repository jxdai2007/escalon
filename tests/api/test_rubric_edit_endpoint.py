"""POST /api/loops/{id}/rubric/edit — user-edited rubric path during plateau.
Persists a new rubric_version, writes a rubric_decision directive, resumes.
Spec §4.10 (plateau modal: approve/reject/edit) and §4.12."""

from __future__ import annotations

import json
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app
from escalon.loop.storage import (
    init_schema,
    insert_rubric_version,
    set_pending_directive,
    set_loop_paused,
    load_rubric_versions,
    pop_pending_directive,
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "edit.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return TestClient(app)


def _raw_conn() -> sqlite3.Connection:
    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def _seed_with_pending_proposal(loop_id: str) -> None:
    conn = _raw_conn()
    try:
        init_schema(conn)
        conn.execute(
            """INSERT INTO loops (id, agent_id, mode, budget_json, continues_from_loop_id, agent_spec_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (loop_id, "test-agent", "optimize", "{}", None, "{}"),
        )
        insert_rubric_version(
            conn, version_id="v0", loop_id=loop_id,
            parent_version_id=None, layer_introduced=0,
            criteria_json=json.dumps([
                {"name": "clarity", "description": "x", "weight": 1.0},
            ]),
            generated_from="initial", council_drift_summary_json=None,
        )
        proposal = {
            "proposed_rubric": {"criteria": [
                {"name": "clarity", "description": "tight, no fluff", "weight": 0.5},
                {"name": "novelty", "description": "fresh framing", "weight": 0.5},
            ]},
        }
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_proposal",
            payload_json=json.dumps(proposal),
            expires_at="2099-01-01T00:00:00+00:00",
        )
        set_loop_paused(conn, loop_id=loop_id, paused=True)
    finally:
        conn.close()


def test_edit_persists_new_version_and_directive(client):
    _seed_with_pending_proposal("loop-1")
    edited = {
        "criteria": [
            {"name": "clarity", "description": "tight, terse", "weight": 0.4},
            {"name": "novelty", "description": "subverts expectation", "weight": 0.6},
        ],
    }
    res = client.post(
        "/api/loops/loop-1/rubric/edit",
        json={"rubric": edited, "rationale": "I want surprise to weight more"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["new_version_id"]
    new_id = body["new_version_id"]

    conn = _raw_conn()
    try:
        versions = load_rubric_versions(conn, loop_id="loop-1")
        ids = [v["id"] for v in versions]
        assert new_id in ids
        new_row = next(v for v in versions if v["id"] == new_id)
        assert new_row["parent_version_id"] == "v0"
        assert new_row["generated_from"] == "user_edit"
        assert json.loads(new_row["criteria_json"]) == edited["criteria"]

        popped = pop_pending_directive(conn, loop_id="loop-1")
        assert popped is not None
        assert popped["kind"] == "rubric_decision"
        decision = json.loads(popped["payload_json"])
        assert decision["approved"] is True
        assert decision["rubric"] == edited
    finally:
        conn.close()


def test_edit_rejects_missing_criteria(client):
    _seed_with_pending_proposal("loop-2")
    res = client.post(
        "/api/loops/loop-2/rubric/edit",
        json={"rubric": {"criteria": []}},
    )
    assert res.status_code == 400


def test_edit_404_when_loop_missing(client):
    res = client.post(
        "/api/loops/none/rubric/edit",
        json={"rubric": {"criteria": [
            {"name": "x", "description": "y", "weight": 1.0},
        ]}},
    )
    assert res.status_code == 404
