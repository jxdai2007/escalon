"""Tests for POST /api/loops/{id}/halt. Spec §10."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_loop


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_halt_known_loop(client):
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L-halt", agent_id="humor", mode="one_shot",
                    budget_json='{"max_iterations":100}', continues_from_loop_id=None)
    finally:
        conn.close()

    resp = client.post("/api/loops/L-halt/halt")
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("halted") is True


def test_halt_unknown_loop_404(client):
    resp = client.post("/api/loops/not-a-real-id/halt")
    assert resp.status_code == 404


def test_halt_marks_db_halted(client):
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L-mark", agent_id="humor", mode="one_shot",
                    budget_json='{"max_iterations":100}', continues_from_loop_id=None)
    finally:
        conn.close()

    client.post("/api/loops/L-mark/halt")

    conn = _conn()
    try:
        row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", ("L-mark",)).fetchone()
    finally:
        conn.close()
    assert row["halt_reason"] == "user"
