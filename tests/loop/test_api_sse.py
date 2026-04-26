"""SSE event stream. Spec §5.5."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.events import Event
from escalon.loop.storage import insert_event, insert_loop


@pytest.fixture
def client_with_seeded_events(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L1", agent_id="t", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)
        for i in range(3):
            insert_event(conn, Event(loop_id="L1", sequence_id=i + 1,
                                     kind="iteration_start",
                                     data={"iter": i + 1, "parent_version_id": "v0"}))
    finally:
        conn.close()
    with TestClient(app) as c:
        yield c


def test_sse_returns_stored_events(client_with_seeded_events):
    resp = client_with_seeded_events.get("/api/loops/L1/events?since=0&replay_only=1")
    assert resp.status_code == 200
    text = resp.text
    assert "iteration_start" in text
    assert "sequence_id" in text


def test_sse_respects_since_param(client_with_seeded_events):
    resp = client_with_seeded_events.get("/api/loops/L1/events?since=2&replay_only=1")
    text = resp.text
    assert text.count("iteration_start") == 1
