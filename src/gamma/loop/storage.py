"""SQLite CRUD for loops, lineage_nodes, events, traces. Spec §7."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .events import Event

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def init_schema(conn: sqlite3.Connection) -> None:
    """Initialize SQLite schema from schema.sql. Idempotent.

    For pre-existing DBs that don't have the v2 columns, ALTERs are wrapped
    in try/except OperationalError per-column (sqlite raises if column exists).
    """
    with _SCHEMA_PATH.open() as f:
        conn.executescript(f.read())

    _add_columns: list[tuple[str, str]] = [
        ("lineage_nodes", "eval_metadata_json TEXT NOT NULL DEFAULT '{}'"),
        ("lineage_nodes", "rubric_version_id TEXT"),
        ("lineage_nodes", "council_metadata_json TEXT NOT NULL DEFAULT '{}'"),
        ("loops", "name TEXT"),
        ("loops", "task_description TEXT"),
        ("loops", "agent_spec_json TEXT"),
        ("loops", "eval_batch_json TEXT"),
        ("loops", "strategies_json TEXT"),
        ("loops", "rubric_json TEXT"),
        ("loops", "models_json TEXT"),
        ("loops", "style_examples_json TEXT"),
        ("loops", "bad_examples_json TEXT"),
        ("loops", "values_text TEXT"),
        ("loops", "calibration_set_json TEXT"),
    ]
    for table, coldef in _add_columns:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {coldef}")  # noqa: S608
            conn.commit()
        except sqlite3.OperationalError:
            pass


def insert_loop(
    conn: sqlite3.Connection,
    *,
    loop_id: str,
    agent_id: str,
    mode: str,
    budget_json: str,
    continues_from_loop_id: str | None,
) -> None:
    """Insert a new loop record."""
    conn.execute(
        "INSERT INTO loops (id, agent_id, mode, budget_json, continues_from_loop_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (loop_id, agent_id, mode, budget_json, continues_from_loop_id),
    )


def set_loop_halted(
    conn: sqlite3.Connection, *, loop_id: str, halt_reason: str
) -> None:
    """Mark a loop as halted with reason."""
    conn.execute(
        "UPDATE loops SET halt_reason=?, halted_at=CURRENT_TIMESTAMP WHERE id=?",
        (halt_reason, loop_id),
    )


def insert_event(conn: sqlite3.Connection, event: Event) -> None:
    """Insert an event record."""
    conn.execute(
        "INSERT INTO events (loop_id, sequence_id, ts, kind, data_json) VALUES (?, ?, ?, ?, ?)",
        (
            event.loop_id,
            event.sequence_id,
            event.ts.isoformat(),
            event.kind,
            json.dumps(event.data),
        ),
    )


def get_events_since(
    conn: sqlite3.Connection, *, loop_id: str, since_sequence_id: int
) -> list[dict[str, Any]]:
    """Get events after a given sequence_id, ordered ascending."""
    rows = conn.execute(
        "SELECT sequence_id, ts, kind, data_json FROM events "
        "WHERE loop_id=? AND sequence_id>? ORDER BY sequence_id ASC",
        (loop_id, since_sequence_id),
    ).fetchall()
    return [
        {
            "sequence_id": r["sequence_id"],
            "ts": r["ts"],
            "kind": r["kind"],
            "data": json.loads(r["data_json"]),
        }
        for r in rows
    ]


def insert_lineage_node(
    conn: sqlite3.Connection,
    *,
    loop_id: str,
    node_id: str,
    parent_id: str | None,
    version_json: str,
    score: float,
    delta_from_parent: float,
    strategy: str | None,
    target: str | None,
    rationale: str | None,
    source: str | None,
    failure_reason: str | None,
    accepted: int,
    layer: int,
    diff_json: str,
    per_criterion_json: str,
    eval_metadata_json: str = "{}",
) -> None:
    """Insert a lineage node record."""
    conn.execute(
        """INSERT INTO lineage_nodes
           (id, loop_id, parent_id, version_json, score, delta_from_parent,
            strategy, target, rationale, source, failure_reason, accepted,
            layer, diff_json, per_criterion_json, eval_metadata_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            node_id,
            loop_id,
            parent_id,
            version_json,
            score,
            delta_from_parent,
            strategy,
            target,
            rationale,
            source,
            failure_reason,
            accepted,
            layer,
            diff_json,
            per_criterion_json,
            eval_metadata_json,
        ),
    )


def load_lineage_nodes(
    conn: sqlite3.Connection, *, loop_id: str
) -> list[dict[str, Any]]:
    """Load all lineage nodes for a loop, ordered by timestamp."""
    rows = conn.execute(
        "SELECT * FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        (loop_id,),
    ).fetchall()
    return [dict(r) for r in rows]
