"""Aggregate metrics endpoint sums across variants (Tango)."""
from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app
from escalon.loop.storage import init_schema, insert_loop, insert_lineage_node, upsert_loop_iteration


@pytest.fixture
def db_with_loop(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    # Insert minimal loop row
    insert_loop(
        conn,
        loop_id="L1",
        agent_id="a",
        mode="one_shot",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    # 3 lineage nodes with cost data
    insert_lineage_node(
        conn,
        loop_id="L1",
        node_id="root",
        parent_id=None,
        version_json="{}",
        score=0.5,
        delta_from_parent=0.0,
        strategy="baseline",
        target="-",
        rationale="-",
        source="-",
        failure_reason=None,
        accepted=True,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=100,
        tokens_out_total=50,
        cost_usd=0.01,
        latency_ms_p50=200,
        latency_ms_p95=400,
    )
    insert_lineage_node(
        conn,
        loop_id="L1",
        node_id="v1",
        parent_id="root",
        version_json="{}",
        score=0.6,
        delta_from_parent=0.1,
        strategy="self-refine",
        target="b0",
        rationale="r",
        source="auto",
        failure_reason=None,
        accepted=True,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=200,
        tokens_out_total=100,
        cost_usd=0.02,
        latency_ms_p50=300,
        latency_ms_p95=600,
    )
    insert_lineage_node(
        conn,
        loop_id="L1",
        node_id="v2",
        parent_id="root",
        version_json="{}",
        score=0.55,
        delta_from_parent=0.05,
        strategy="critic-insert",
        target="b0",
        rationale="r",
        source="auto",
        failure_reason="below threshold",
        accepted=False,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=150,
        tokens_out_total=75,
        cost_usd=0.015,
        latency_ms_p50=250,
        latency_ms_p95=500,
    )
    upsert_loop_iteration(
        conn,
        loop_id="L1",
        iter_n=1,
        selector_steps_used=8,
        selector_tools_called_json='{"arxiv_search":3,"final_picks":1}',
    )
    conn.close()
    return db


def test_aggregate_metrics(db_with_loop):
    client = TestClient(app)
    resp = client.get("/api/loops/L1/metrics")
    assert resp.status_code == 200
    m = resp.json()

    # Tokens summed across variants
    assert m["tokens_in_total"] == 100 + 200 + 150  # 450
    assert m["tokens_out_total"] == 50 + 100 + 75   # 225
    assert m["cost_usd"] == pytest.approx(0.01 + 0.02 + 0.015)
    assert m["n_variants"] == 3
    assert m["baseline_score"] == pytest.approx(0.5)
    assert m["best_score"] == pytest.approx(0.6)
    assert m["score_delta"] == pytest.approx(0.1)
    assert m["n_iters"] == 1
    assert m["selector_steps_total"] == 8
    assert m["selector_tools_called"] == {"arxiv_search": 3, "final_picks": 1}
    assert m["compositions_discovered"] == 0


def test_metrics_404_unknown_loop(db_with_loop):
    client = TestClient(app)
    resp = client.get("/api/loops/no-such-loop/metrics")
    assert resp.status_code == 404
