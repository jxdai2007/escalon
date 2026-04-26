"""Tasks 12 + 13 — /api/loops/{id}/metrics endpoint + metric fields in /tree."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.loop.storage import init_schema, insert_lineage_node, insert_loop


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    db = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return db


@pytest.fixture()
def client(db_path):
    from escalon.api.main import app
    return TestClient(app)


@pytest.fixture()
def loop_with_metrics(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(
        conn,
        loop_id="loop-m",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-m",
        node_id="n0",
        parent_id=None,
        version_json="{}",
        score=0.75,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source="root",
        failure_reason=None,
        accepted=True,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=300,
        tokens_out_total=150,
        reasoning_tokens_total=10,
        cost_usd=0.005,
        latency_ms_p50=200,
        latency_ms_p95=450,
        turns_avg=1.5,
        tool_turns_avg=0.0,
        n_samples=3,
        score_ci_low=0.65,
        score_ci_high=0.85,
        score_std=0.05,
    )
    conn.close()
    return "loop-m"


# ─── Task 12: /metrics endpoint ───────────────────────────────────────────────

def test_metrics_returns_200(client, loop_with_metrics):
    resp = client.get(f"/api/loops/{loop_with_metrics}/metrics")
    assert resp.status_code == 200


def test_metrics_returns_atom_fields(client, loop_with_metrics):
    resp = client.get(f"/api/loops/{loop_with_metrics}/metrics")
    data = resp.json()
    assert "tokens_in_total" in data
    assert data["tokens_in_total"] == 300
    assert data["cost_usd"] == pytest.approx(0.005)
    assert data["n_samples"] == 3


def test_metrics_404_for_unknown_loop(client, db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    init_schema(conn)
    conn.close()
    resp = client.get("/api/loops/nonexistent-loop/metrics")
    assert resp.status_code == 404


# ─── Task 13: /tree includes metric fields ────────────────────────────────────

def test_tree_nodes_include_metric_fields(client, loop_with_metrics):
    resp = client.get(f"/api/loops/{loop_with_metrics}/tree")
    assert resp.status_code == 200
    data = resp.json()
    nodes = data["nodes"]
    assert len(nodes) == 1
    node = nodes[0]
    assert "tokens_in_total" in node
    assert node["tokens_in_total"] == 300
    assert node["n_samples"] == 3
    assert "cost_usd" in node
