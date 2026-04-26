"""Strategy proposals API. Phase 9 Task 11."""
from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.loop.storage import (
    init_schema, insert_loop, insert_strategy_proposal,
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "p.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db_path))
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id="loop-1", agent_id="t", mode="one_shot",
                budget_json='{"max_iterations": 1}', continues_from_loop_id=None)
    c.close()
    from escalon.api.main import app
    return TestClient(app)


def _seed(db_path, proposal_id: str, status: str = "pending"):
    c = sqlite3.connect(db_path, isolation_level=None)
    c.row_factory = sqlite3.Row
    insert_strategy_proposal(
        c, proposal_id=proposal_id, loop_id="loop-1",
        name=f"strat_{proposal_id}", description="d",
        source_urls=["https://example.test/x"], authority_score=0.7,
        estimated_effort="atomic", pseudocode="...",
        status=status,
    )
    c.close()


def test_list_returns_all_proposals(client, tmp_path, monkeypatch):
    db_path = tmp_path / "p.sqlite"
    _seed(db_path, "p1")
    _seed(db_path, "p2", status="auto_injected")
    res = client.get("/api/loops/loop-1/proposals")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    names = {p["name"] for p in body["proposals"]}
    assert names == {"strat_p1", "strat_p2"}


def test_list_filters_by_status(client, tmp_path):
    db_path = tmp_path / "p.sqlite"
    _seed(db_path, "p1")
    _seed(db_path, "p2", status="auto_injected")
    res = client.get("/api/loops/loop-1/proposals?status=pending")
    assert res.status_code == 200
    names = [p["name"] for p in res.json()["proposals"]]
    assert names == ["strat_p1"]


def test_list_404_when_loop_missing(client):
    res = client.get("/api/loops/nope/proposals")
    assert res.status_code == 404


def test_approve_marks_user_approved(client, tmp_path):
    db_path = tmp_path / "p.sqlite"
    _seed(db_path, "p1")
    res = client.post("/api/loops/loop-1/proposals/p1/approve")
    assert res.status_code == 200
    assert res.json()["status"] == "user_approved"
    res2 = client.get("/api/loops/loop-1/proposals?status=user_approved")
    assert len(res2.json()["proposals"]) == 1


def test_reject_marks_rejected(client, tmp_path):
    db_path = tmp_path / "p.sqlite"
    _seed(db_path, "p1")
    res = client.post("/api/loops/loop-1/proposals/p1/reject")
    assert res.status_code == 200
    assert res.json()["status"] == "rejected"


def test_approve_404_when_proposal_missing(client):
    res = client.post("/api/loops/loop-1/proposals/missing/approve")
    assert res.status_code == 404
