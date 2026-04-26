"""Tests for POST /api/loops/{id}/start. Spec §7.2."""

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


def test_start_returns_202_for_known_loop(client):
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L-start", agent_id="humor", mode="one_shot",
                    budget_json='{"max_iterations":1,"plateau_patience":null}',
                    continues_from_loop_id=None)
    finally:
        conn.close()

    resp = client.post("/api/loops/L-start/start")
    assert resp.status_code in (200, 202)
    body = resp.json()
    assert body.get("started") is True


def test_start_unknown_loop_404(client):
    resp = client.post("/api/loops/not-a-real-id/start")
    assert resp.status_code == 404
