"""End-to-end test: cost data flows from cost_meter -> lineage_nodes (Sierra)."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.loop.cost_meter import CostMeter, cost_delta
from escalon.loop.storage import init_schema, add_lineage_node


def test_cost_meter_snapshot_delta():
    cm = CostMeter()
    s0 = cm.snapshot()
    cm.record(provider="openrouter/moonshotai/kimi-k2-0905",
              tokens_in=1000, tokens_out=500)
    s1 = cm.snapshot()
    d = cost_delta(s0, s1)
    assert d["tokens_in"] == 1000
    assert d["tokens_out"] == 500
    assert d["cost_usd"] > 0
    assert d["n_calls"] == 1


def test_cost_meter_snapshot_zero():
    cm = CostMeter()
    s0 = cm.snapshot()
    s1 = cm.snapshot()
    d = cost_delta(s0, s1)
    assert d["tokens_in"] == 0
    assert d["tokens_out"] == 0
    assert d["cost_usd"] == 0.0
    assert d["n_calls"] == 0


def test_lineage_persists_cost_columns(tmp_path):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    add_lineage_node(
        conn,
        loop_id="L1",
        node_id="v1",
        parent_id=None,
        version_json="{}",
        score=0.8,
        delta_from_parent=0.0,
        strategy="self-refine",
        target="block_0",
        rationale="x",
        source="auto",
        failure_reason=None,
        accepted=1,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=1234,
        tokens_out_total=567,
        reasoning_tokens_total=100,
        cost_usd=0.0123,
        latency_ms_p50=2500,
        latency_ms_p95=4500,
    )

    row = conn.execute(
        "SELECT tokens_in_total, tokens_out_total, cost_usd, latency_ms_p50 "
        "FROM lineage_nodes WHERE id='v1'",
    ).fetchone()
    assert row["tokens_in_total"] == 1234
    assert row["tokens_out_total"] == 567
    assert row["cost_usd"] == pytest.approx(0.0123)
    assert row["latency_ms_p50"] == 2500
