"""Tests for v2 storage migrations: new columns on loops, new rubric_versions and pending_directives tables."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.loop.storage import init_schema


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


def test_init_schema_migrates_partial_v1_db(tmp_path):
    """init_schema must add missing v2 columns to a pre-existing v1 DB."""
    import sqlite3 as _sql
    from escalon.loop.storage import init_schema as _init

    db = tmp_path / "v1.db"
    c = _sql.connect(db, isolation_level=None)
    c.row_factory = _sql.Row
    # Simulate a v1 DB with original loops + lineage_nodes shape (no v2 columns)
    c.executescript("""
        CREATE TABLE loops (
            id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            mode TEXT NOT NULL,
            budget_json TEXT NOT NULL,
            continues_from_loop_id TEXT REFERENCES loops(id),
            started_at TEXT DEFAULT CURRENT_TIMESTAMP,
            halt_reason TEXT,
            halted_at TEXT
        );
        CREATE TABLE lineage_nodes (
            id TEXT PRIMARY KEY,
            loop_id TEXT NOT NULL REFERENCES loops(id),
            parent_id TEXT REFERENCES lineage_nodes(id),
            version_json TEXT NOT NULL,
            score REAL NOT NULL,
            delta_from_parent REAL NOT NULL,
            strategy TEXT,
            target TEXT,
            rationale TEXT,
            source TEXT,
            failure_reason TEXT,
            accepted INTEGER NOT NULL,
            layer INTEGER NOT NULL,
            diff_json TEXT NOT NULL,
            per_criterion_json TEXT NOT NULL,
            ts TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)

    _init(c)

    # Verify v2 columns on loops were added
    loops_cols = {row["name"] for row in c.execute("PRAGMA table_info(loops)")}
    for col in (
        "name", "task_description", "agent_spec_json", "eval_batch_json",
        "strategies_json", "rubric_json", "models_json",
        "style_examples_json", "bad_examples_json", "values_text",
        "calibration_set_json",
    ):
        assert col in loops_cols, f"v2 column {col!r} missing after migration"

    # Verify v2 columns on lineage_nodes were added
    ln_cols = {row["name"] for row in c.execute("PRAGMA table_info(lineage_nodes)")}
    assert "rubric_version_id" in ln_cols
    assert "council_metadata_json" in ln_cols
    assert "eval_metadata_json" in ln_cols

    # Verify new tables exist
    tables = {row["name"] for row in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    assert "rubric_versions" in tables
    assert "pending_directives" in tables

    c.close()
