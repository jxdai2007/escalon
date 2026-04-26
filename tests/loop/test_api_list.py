"""Tests for GET /api/loops list endpoint. Spec §7.2."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_lineage_node, insert_loop


@pytest.fixture
def client_with_seed(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L1", agent_id="humor", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)
        insert_loop(conn, loop_id="L2", agent_id="coder", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)

        # L1: baseline v0 (0.50) → v1 accepted (0.55) → v2 accepted (0.62) + v3 rejected (0.61)
        for nid, parent, score, delta, accepted, layer in [
            ("L1-v0", None, 0.50, 0.0, 1, 0),
            ("L1-v1", "L1-v0", 0.55, 0.05, 1, 1),
            ("L1-v2", "L1-v1", 0.62, 0.07, 1, 2),
            ("L1-v3", "L1-v2", 0.61, -0.01, 0, 2),
        ]:
            insert_lineage_node(
                conn, loop_id="L1", node_id=nid, parent_id=parent,
                version_json='{"id":"' + nid + '"}', score=score,
                delta_from_parent=delta, strategy=None, target=None,
                rationale=None, source="root" if parent is None else "auto",
                failure_reason=None, accepted=accepted, layer=layer,
                diff_json="{}", per_criterion_json="{}",
            )
        # L2: baseline only, halted
        insert_lineage_node(
            conn, loop_id="L2", node_id="L2-v0", parent_id=None,
            version_json='{"id":"L2-v0"}', score=0.40, delta_from_parent=0.0,
            strategy=None, target=None, rationale=None, source="root",
            failure_reason=None, accepted=1, layer=0, diff_json="{}", per_criterion_json="{}",
        )
        conn.execute("UPDATE loops SET halt_reason='budget_iter' WHERE id='L2'")
    finally:
        conn.close()
    with TestClient(app) as c:
        yield c


def test_list_returns_loops_most_recent_first(client_with_seed):
    resp = client_with_seed.get("/api/loops")
    assert resp.status_code == 200
    body = resp.json()
    assert "loops" in body
    assert len(body["loops"]) == 2


def test_list_includes_derived_fields(client_with_seed):
    resp = client_with_seed.get("/api/loops")
    loops = resp.json()["loops"]
    l1 = next(lp for lp in loops if lp["id"] == "L1")
    assert l1["status"] == "running"
    assert l1["baseline_score"] == 0.50
    assert l1["best_score"] == 0.62
    assert abs(l1["delta"] - 0.12) < 1e-6
    assert l1["layers"] == 2
    assert l1["iters"] == 3
    assert l1["score_by_layer"] == [0.50, 0.55, 0.62]
    assert l1["halt_reason"] is None


def test_list_status_halted(client_with_seed):
    loops = client_with_seed.get("/api/loops").json()["loops"]
    l2 = next(lp for lp in loops if lp["id"] == "L2")
    assert l2["status"] == "halted"
    assert l2["halt_reason"] == "budget_iter"


def test_list_filter_by_status(client_with_seed):
    resp = client_with_seed.get("/api/loops", params={"status": "running"})
    loops = resp.json()["loops"]
    assert len(loops) == 1
    assert loops[0]["id"] == "L1"


def test_list_respects_limit(client_with_seed):
    resp = client_with_seed.get("/api/loops", params={"limit": 1})
    assert len(resp.json()["loops"]) == 1
