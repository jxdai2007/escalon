"""Tests for GET /api/loops/{id}/nodes/{node_id}. Spec §7.2."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_lineage_node, insert_loop


@pytest.fixture
def client_with_node(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    conn = _conn()
    try:
        insert_loop(
            conn,
            loop_id="L1",
            agent_id="humor",
            mode="one_shot",
            budget_json="{}",
            continues_from_loop_id=None,
        )
        insert_lineage_node(
            conn,
            loop_id="L1",
            node_id="nd_v0",
            parent_id=None,
            version_json='{"id":"nd_v0","spec":{"blocks":[]}}',
            score=0.50,
            delta_from_parent=0.0,
            strategy=None,
            target=None,
            rationale=None,
            source="root",
            failure_reason=None,
            accepted=1,
            layer=0,
            diff_json="{}",
            per_criterion_json='{"c1":0.5}',
        )
        insert_lineage_node(
            conn,
            loop_id="L1",
            node_id="nd_v1",
            parent_id="nd_v0",
            version_json='{"id":"nd_v1"}',
            score=0.45,
            delta_from_parent=-0.05,
            strategy="prompt-rewrite",
            target="b0",
            rationale="the block prompt was too terse",
            source="auto",
            failure_reason="delta=-0.050 below threshold",
            accepted=0,
            layer=0,
            diff_json='{"prompt":"new"}',
            per_criterion_json='{"c1":0.4}',
        )
    finally:
        conn.close()
    with TestClient(app) as c:
        yield c


def test_get_node_detail_returns_full_node(client_with_node):
    resp = client_with_node.get("/api/loops/L1/nodes/nd_v1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "nd_v1"
    assert body["strategy"] == "prompt-rewrite"
    assert body["target"] == "b0"
    assert body["accepted"] is False
    assert body["per_criterion_scores"] == {"c1": 0.4}
    assert body["diff_from_parent"] == {"prompt": "new"}


def test_get_node_404_unknown(client_with_node):
    resp = client_with_node.get("/api/loops/L1/nodes/not-a-real-node")
    assert resp.status_code == 404


def test_get_node_rejected_includes_failure_reason(client_with_node):
    body = client_with_node.get("/api/loops/L1/nodes/nd_v1").json()
    assert body["failure_reason"] is not None
