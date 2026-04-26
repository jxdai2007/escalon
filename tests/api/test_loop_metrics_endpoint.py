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


# ─── Savings UI: baseline/optimized tokens & turns ──────────────────────────────

def _add_winner(db_path, *, loop_id="loop-m", parent="n0", node_id="n1",
                score=0.9, tokens_in=200, tokens_out=80, n_samples=4,
                turns_avg=1.0, accepted=1):
    """Insert one accepted-spine descendant for the savings tests."""
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_lineage_node(
        conn,
        loop_id=loop_id,
        node_id=node_id,
        parent_id=parent,
        version_json="{}",
        score=score,
        delta_from_parent=0.15,
        strategy="prompt_edit",
        target="block_a",
        rationale=None,
        source="mutator",
        failure_reason=None,
        accepted=accepted,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=tokens_in,
        tokens_out_total=tokens_out,
        reasoning_tokens_total=5,
        cost_usd=0.003,
        latency_ms_p50=180,
        latency_ms_p95=400,
        turns_avg=turns_avg,
        tool_turns_avg=0.0,
        n_samples=n_samples,
        score_ci_low=0.85,
        score_ci_high=0.95,
        score_std=0.04,
    )
    conn.close()


def test_metrics_savings_baseline_and_winner(client, loop_with_metrics, db_path):
    """(a) baseline + accepted winner → all four savings fields populated."""
    _add_winner(db_path)  # tokens=(200+80)/4=70, turns_avg=1.0
    resp = client.get(f"/api/loops/{loop_with_metrics}/metrics")
    data = resp.json()
    # baseline fixture: (300+150)/3 = 150, turns_avg=1.5
    assert data["baseline_tokens_per_sample"] == pytest.approx(150.0)
    assert data["optimized_tokens_per_sample"] == pytest.approx(70.0)
    assert data["baseline_turns_avg"] == pytest.approx(1.5)
    assert data["optimized_turns_avg"] == pytest.approx(1.0)


def test_metrics_savings_baseline_only_no_winner(client, loop_with_metrics, db_path):
    """(b) baseline only (no accepted descendant) → optimized fields are None."""
    # No descendant inserted at all.
    resp = client.get(f"/api/loops/{loop_with_metrics}/metrics")
    data = resp.json()
    assert data["baseline_tokens_per_sample"] == pytest.approx(150.0)
    assert data["baseline_turns_avg"] == pytest.approx(1.5)
    assert data["optimized_tokens_per_sample"] is None
    assert data["optimized_turns_avg"] is None


def test_metrics_savings_rejected_descendant_not_winner(client, loop_with_metrics, db_path):
    """A descendant exists but is not accepted → optimized fields stay None.
    Guards against picking up failed proposals as the "winner".
    """
    _add_winner(db_path, accepted=0)
    resp = client.get(f"/api/loops/{loop_with_metrics}/metrics")
    data = resp.json()
    assert data["optimized_tokens_per_sample"] is None
    assert data["optimized_turns_avg"] is None


def test_metrics_savings_no_lineage_all_none(client, db_path):
    """(c) loop with no lineage rows at all → all four fields None."""
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(
        conn, loop_id="loop-empty", agent_id="a", mode="optimize",
        budget_json="{}", continues_from_loop_id=None,
    )
    conn.close()
    resp = client.get("/api/loops/loop-empty/metrics")
    data = resp.json()
    assert data["baseline_tokens_per_sample"] is None
    assert data["optimized_tokens_per_sample"] is None
    assert data["baseline_turns_avg"] is None
    assert data["optimized_turns_avg"] is None


def test_metrics_savings_baseline_missing_n_samples_is_none(client, db_path):
    """Baseline row exists but n_samples=0 → baseline tokens_per_sample is None
    (avoid div-by-zero / misleading zero in the UI).
    """
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(
        conn, loop_id="loop-zero", agent_id="a", mode="optimize",
        budget_json="{}", continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn, loop_id="loop-zero", node_id="n0", parent_id=None,
        version_json="{}", score=0.5, delta_from_parent=0.0,
        strategy=None, target=None, rationale=None, source="root",
        failure_reason=None, accepted=1, layer=0,
        diff_json="{}", per_criterion_json="{}",
        tokens_in_total=100, tokens_out_total=50,
        reasoning_tokens_total=0, cost_usd=0.001,
        latency_ms_p50=100, latency_ms_p95=200,
        turns_avg=2.0, tool_turns_avg=0.0,
        n_samples=0,  # ← guard against div-by-zero
        score_ci_low=0.4, score_ci_high=0.6, score_std=0.1,
    )
    conn.close()
    resp = client.get("/api/loops/loop-zero/metrics")
    data = resp.json()
    assert data["baseline_tokens_per_sample"] is None
    # turns_avg is its own field — still surfaced even when n_samples=0
    assert data["baseline_turns_avg"] == pytest.approx(2.0)
