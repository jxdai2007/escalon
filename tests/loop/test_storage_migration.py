"""Tests for v2 storage migrations: new columns on loops, new rubric_versions and pending_directives tables."""
from __future__ import annotations

import sqlite3

import pytest

from gamma.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "test.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_loops_has_v2_columns(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(loops)")}
    expected = {
        "name", "task_description", "agent_spec_json", "eval_batch_json",
        "strategies_json", "rubric_json", "models_json",
        "style_examples_json", "bad_examples_json", "values_text",
        "calibration_set_json",
    }
    missing = expected - cols
    assert not missing, f"missing columns: {missing}"


def test_rubric_versions_table_exists(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(rubric_versions)")}
    expected = {
        "id", "loop_id", "parent_version_id", "layer_introduced",
        "criteria_json", "generated_from", "council_drift_summary_json", "created_at",
    }
    assert expected <= cols, f"missing columns in rubric_versions: {expected - cols}"


def test_pending_directives_table_exists(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(pending_directives)")}
    expected = {"loop_id", "kind", "payload_json", "expires_at", "created_at"}
    assert expected <= cols, f"missing columns in pending_directives: {expected - cols}"


def test_lineage_nodes_has_v2_columns(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(lineage_nodes)")}
    assert "rubric_version_id" in cols
    assert "council_metadata_json" in cols


def test_init_schema_idempotent(conn):
    """Running init_schema twice must not raise."""
    init_schema(conn)
    init_schema(conn)
