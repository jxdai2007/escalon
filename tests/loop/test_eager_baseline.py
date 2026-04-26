"""Task 8 — get_baseline_node returns the L0 row for a loop."""

import sqlite3

import pytest

from escalon.loop.storage import get_baseline_node, init_schema, insert_lineage_node, insert_loop


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_schema(c)
    return c


def test_get_baseline_node_returns_layer_zero_row(conn):
    insert_loop(
        conn,
        loop_id="loop-bl",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-bl",
        node_id="root",
        parent_id=None,
        version_json="{}",
        score=0.6,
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
        n_samples=3,
        tokens_in_total=30,
    )
    row = get_baseline_node(conn, loop_id="loop-bl")
    assert row is not None
    assert row["id"] == "root"
    assert row["layer"] == 0


def test_get_baseline_node_returns_none_when_no_nodes(conn):
    insert_loop(
        conn,
        loop_id="loop-empty",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    row = get_baseline_node(conn, loop_id="loop-empty")
    assert row is None


def test_get_baseline_node_skips_non_zero_layers(conn):
    insert_loop(
        conn,
        loop_id="loop-multi",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-multi",
        node_id="root",
        parent_id=None,
        version_json="{}",
        score=0.5,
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
    )
    insert_lineage_node(
        conn,
        loop_id="loop-multi",
        node_id="v1",
        parent_id="root",
        version_json="{}",
        score=0.7,
        delta_from_parent=0.2,
        strategy="rewrite",
        target="prompt",
        rationale=None,
        source="auto",
        failure_reason=None,
        accepted=True,
        layer=1,
        diff_json="{}",
        per_criterion_json="{}",
    )
    row = get_baseline_node(conn, loop_id="loop-multi")
    assert row["id"] == "root"
    assert row["layer"] == 0
