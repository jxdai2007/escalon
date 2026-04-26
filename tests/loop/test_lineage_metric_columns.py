"""Task 4 — lineage_nodes must have 12 metric columns after init_schema."""

import sqlite3

import pytest

from escalon.loop.storage import init_schema, insert_lineage_node, insert_loop

METRIC_COLS = [
    "tokens_in_total",
    "tokens_out_total",
    "reasoning_tokens_total",
    "cost_usd",
    "latency_ms_p50",
    "latency_ms_p95",
    "turns_avg",
    "tool_turns_avg",
    "n_samples",
    "score_ci_low",
    "score_ci_high",
    "score_std",
]


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_schema(c)
    return c


def test_schema_has_all_metric_columns(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(lineage_nodes)")}
    missing = [c for c in METRIC_COLS if c not in cols]
    assert missing == [], f"missing columns: {missing}"


def test_insert_lineage_node_accepts_metric_kwargs(conn):
    insert_loop(
        conn,
        loop_id="loop-1",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-1",
        node_id="n1",
        parent_id=None,
        version_json="{}",
        score=0.8,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=True,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=100,
        tokens_out_total=50,
        reasoning_tokens_total=10,
        cost_usd=0.001,
        latency_ms_p50=200,
        latency_ms_p95=400,
        turns_avg=1.0,
        tool_turns_avg=0.0,
        n_samples=3,
        score_ci_low=0.7,
        score_ci_high=0.9,
        score_std=0.05,
    )
    rows = conn.execute("SELECT * FROM lineage_nodes WHERE id='n1'").fetchall()
    assert len(rows) == 1
    row = dict(rows[0])
    assert row["tokens_in_total"] == 100
    assert row["cost_usd"] == pytest.approx(0.001)
    assert row["n_samples"] == 3


def test_insert_lineage_node_metric_kwargs_default_none(conn):
    """Omitting metric kwargs → stored as NULL (no error)."""
    insert_loop(
        conn,
        loop_id="loop-2",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-2",
        node_id="n2",
        parent_id=None,
        version_json="{}",
        score=0.5,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=False,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
    )
    row = dict(conn.execute("SELECT * FROM lineage_nodes WHERE id='n2'").fetchone())
    assert row["tokens_in_total"] is None
    assert row["cost_usd"] is None
