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
        ("loops", "paused INTEGER NOT NULL DEFAULT 0"),
        ("loops", "bakeoff_id TEXT"),
        # Metric atoms (Task 4)
        ("lineage_nodes", "tokens_in_total INTEGER"),
        ("lineage_nodes", "tokens_out_total INTEGER"),
        ("lineage_nodes", "reasoning_tokens_total INTEGER"),
        ("lineage_nodes", "cost_usd REAL"),
        ("lineage_nodes", "latency_ms_p50 INTEGER"),
        ("lineage_nodes", "latency_ms_p95 INTEGER"),
        ("lineage_nodes", "turns_avg REAL"),
        ("lineage_nodes", "tool_turns_avg REAL"),
        ("lineage_nodes", "n_samples INTEGER"),
        ("lineage_nodes", "score_ci_low REAL"),
        ("lineage_nodes", "score_ci_high REAL"),
        ("lineage_nodes", "score_std REAL"),
    ]
    for table, coldef in _add_columns:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {coldef}")  # noqa: S608
            conn.commit()
        except sqlite3.OperationalError:
            pass

    conn.execute("""
        CREATE TABLE IF NOT EXISTS loop_iterations (
            loop_id                       TEXT NOT NULL,
            iter_n                        INTEGER NOT NULL,
            started_at                    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            iter_research_trace_json      TEXT,
            selector_steps_used           INTEGER,
            selector_tools_called_json    TEXT,
            PRIMARY KEY (loop_id, iter_n)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS proposal_library (
            loop_id           TEXT NOT NULL,
            name              TEXT NOT NULL,
            description       TEXT,
            plan_json         TEXT NOT NULL,
            source_urls_json  TEXT,
            rationale         TEXT,
            created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            pick_count        INTEGER NOT NULL DEFAULT 0,
            win_count         INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (loop_id, name)
        )
    """)


def insert_loop(
    conn: sqlite3.Connection,
    *,
    loop_id: str,
    agent_id: str,
    mode: str,
    budget_json: str,
    continues_from_loop_id: str | None,
    name: str | None = None,
    task_description: str | None = None,
    agent_spec_json: str | None = None,
    eval_batch_json: str | None = None,
    strategies_json: str | None = None,
    rubric_json: str | None = None,
    models_json: str | None = None,
    style_examples_json: str | None = None,
    bad_examples_json: str | None = None,
    values_text: str | None = None,
    calibration_set_json: str | None = None,
    bakeoff_id: str | None = None,
) -> None:
    """Insert a new loop record. v2 fields are optional for back-compat."""
    conn.execute(
        """INSERT INTO loops
           (id, agent_id, mode, budget_json, continues_from_loop_id,
            name, task_description, agent_spec_json, eval_batch_json,
            strategies_json, rubric_json, models_json,
            style_examples_json, bad_examples_json, values_text,
            calibration_set_json, bakeoff_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            loop_id, agent_id, mode, budget_json, continues_from_loop_id,
            name, task_description, agent_spec_json, eval_batch_json,
            strategies_json, rubric_json, models_json,
            style_examples_json, bad_examples_json, values_text,
            calibration_set_json, bakeoff_id,
        ),
    )


def update_loop_eval_batch(
    conn: sqlite3.Connection, *, loop_id: str, eval_batch_json: str
) -> None:
    """Update the eval_batch_json on an existing loop record."""
    conn.execute(
        "UPDATE loops SET eval_batch_json=? WHERE id=?",
        (eval_batch_json, loop_id),
    )


def update_loop_rubric(
    conn: sqlite3.Connection, *, loop_id: str, rubric_json: str
) -> None:
    """Update the rubric_json on an existing loop record."""
    conn.execute(
        "UPDATE loops SET rubric_json=? WHERE id=?",
        (rubric_json, loop_id),
    )


def set_loop_halted(
    conn: sqlite3.Connection, *, loop_id: str, halt_reason: str
) -> None:
    """Mark a loop as halted with reason."""
    conn.execute(
        "UPDATE loops SET halt_reason=?, halted_at=CURRENT_TIMESTAMP WHERE id=?",
        (halt_reason, loop_id),
    )


def set_loop_paused(
    conn: sqlite3.Connection, *, loop_id: str, paused: bool
) -> None:
    """Persist pause state to loops.paused (0 or 1)."""
    conn.execute(
        "UPDATE loops SET paused=? WHERE id=?",
        (1 if paused else 0, loop_id),
    )


def is_loop_paused(conn: sqlite3.Connection, *, loop_id: str) -> bool:
    """Read loops.paused as bool. Returns False if loop missing."""
    row = conn.execute(
        "SELECT paused FROM loops WHERE id=?", (loop_id,)
    ).fetchone()
    if row is None:
        return False
    return bool(row[0])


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
    # Metric atoms
    tokens_in_total: int | None = None,
    tokens_out_total: int | None = None,
    reasoning_tokens_total: int | None = None,
    cost_usd: float | None = None,
    latency_ms_p50: int | None = None,
    latency_ms_p95: int | None = None,
    turns_avg: float | None = None,
    tool_turns_avg: float | None = None,
    n_samples: int | None = None,
    score_ci_low: float | None = None,
    score_ci_high: float | None = None,
    score_std: float | None = None,
) -> None:
    """Insert a lineage node record."""
    conn.execute(
        """INSERT INTO lineage_nodes
           (id, loop_id, parent_id, version_json, score, delta_from_parent,
            strategy, target, rationale, source, failure_reason, accepted,
            layer, diff_json, per_criterion_json, eval_metadata_json,
            tokens_in_total, tokens_out_total, reasoning_tokens_total,
            cost_usd, latency_ms_p50, latency_ms_p95,
            turns_avg, tool_turns_avg, n_samples,
            score_ci_low, score_ci_high, score_std)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
            tokens_in_total,
            tokens_out_total,
            reasoning_tokens_total,
            cost_usd,
            latency_ms_p50,
            latency_ms_p95,
            turns_avg,
            tool_turns_avg,
            n_samples,
            score_ci_low,
            score_ci_high,
            score_std,
        ),
    )


# Alias for backward-compat and test convenience (Sierra)
add_lineage_node = insert_lineage_node


def get_baseline_node(
    conn: sqlite3.Connection, *, loop_id: str
) -> sqlite3.Row | None:
    """Return the layer-0 (root) lineage node for a loop, or None if absent."""
    return conn.execute(
        "SELECT * FROM lineage_nodes WHERE loop_id=? AND layer=0 ORDER BY ts ASC LIMIT 1",
        (loop_id,),
    ).fetchone()


def load_lineage_nodes(
    conn: sqlite3.Connection, *, loop_id: str
) -> list[dict[str, Any]]:
    """Load all lineage nodes for a loop, ordered by timestamp."""
    rows = conn.execute(
        "SELECT * FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        (loop_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def load_loop_meta(conn: sqlite3.Connection, *, loop_id: str) -> dict[str, Any] | None:
    """Load the full loops row. Returns None if not found."""
    row = conn.execute(
        """SELECT id, agent_id, mode, budget_json, started_at, halt_reason, halted_at,
                  name, task_description, agent_spec_json, eval_batch_json,
                  strategies_json, rubric_json, models_json,
                  style_examples_json, bad_examples_json, values_text,
                  calibration_set_json
           FROM loops WHERE id=?""",
        (loop_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def insert_rubric_version(
    conn: sqlite3.Connection, *,
    version_id: str,
    loop_id: str,
    parent_version_id: str | None,
    layer_introduced: int,
    criteria_json: str,
    generated_from: str,
    council_drift_summary_json: str | None,
) -> None:
    """Insert a rubric version record. Each version is immutable; mutations create new rows."""
    conn.execute(
        """INSERT INTO rubric_versions
           (id, loop_id, parent_version_id, layer_introduced,
            criteria_json, generated_from, council_drift_summary_json)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (version_id, loop_id, parent_version_id, layer_introduced,
         criteria_json, generated_from, council_drift_summary_json),
    )


def get_current_rubric_version_id(
    conn: sqlite3.Connection, *, loop_id: str,
) -> str | None:
    """Return the most recent rubric version id for a loop, or None."""
    row = conn.execute(
        "SELECT id FROM rubric_versions WHERE loop_id=? "
        "ORDER BY created_at DESC LIMIT 1",
        (loop_id,),
    ).fetchone()
    return row["id"] if row else None


def load_rubric_versions(conn: sqlite3.Connection, *, loop_id: str) -> list[dict[str, Any]]:
    """Load all rubric versions for a loop, ordered by creation time ascending."""
    rows = conn.execute(
        "SELECT * FROM rubric_versions WHERE loop_id=? ORDER BY created_at ASC",
        (loop_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def set_pending_directive(
    conn: sqlite3.Connection, *,
    loop_id: str, kind: str, payload_json: str, expires_at: str,
) -> None:
    """Set the pending directive for a loop. There is at most one pending directive per loop."""
    conn.execute(
        """INSERT OR REPLACE INTO pending_directives
           (loop_id, kind, payload_json, expires_at)
           VALUES (?, ?, ?, ?)""",
        (loop_id, kind, payload_json, expires_at),
    )


def pop_pending_directive(
    conn: sqlite3.Connection, *, loop_id: str,
) -> dict[str, Any] | None:
    """Read-then-delete the pending directive for a loop. Returns None if absent.

    Not transactional: the SELECT and DELETE are separate autocommit operations
    (the project uses ``isolation_level=None``). Safe under the current single-
    writer-per-loop assumption (only the engine task for that loop calls this).
    Wrap in ``BEGIN``/``COMMIT`` if multiple connections might race on the same
    loop_id.
    """
    row = conn.execute(
        "SELECT loop_id, kind, payload_json, expires_at, created_at "
        "FROM pending_directives WHERE loop_id=?",
        (loop_id,),
    ).fetchone()
    if row is None:
        return None
    conn.execute("DELETE FROM pending_directives WHERE loop_id=?", (loop_id,))
    return dict(row)


def insert_strategy_proposal(
    conn: sqlite3.Connection,
    *,
    proposal_id: str,
    loop_id: str,
    name: str,
    description: str,
    authority_score: float,
    estimated_effort: str,
    pseudocode: str,
    source_urls: list[str],
    status: str = "pending",
) -> None:
    """Insert a new strategy proposal row."""
    conn.execute(
        """INSERT INTO strategy_proposals
           (id, loop_id, name, description, authority_score, estimated_effort,
            pseudocode, source_urls_json, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            proposal_id, loop_id, name, description, authority_score,
            estimated_effort, pseudocode, json.dumps(source_urls), status,
        ),
    )


def load_strategy_proposals(
    conn: sqlite3.Connection, *, loop_id: str, status: str | None = None,
) -> list[dict]:
    """Load proposals for a loop, newest first. Optionally filter by status."""
    if status is None:
        rows = conn.execute(
            "SELECT id, loop_id, name, description, authority_score, "
            "estimated_effort, pseudocode, source_urls_json, status, created_at "
            "FROM strategy_proposals WHERE loop_id=? ORDER BY created_at DESC",
            (loop_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, loop_id, name, description, authority_score, "
            "estimated_effort, pseudocode, source_urls_json, status, created_at "
            "FROM strategy_proposals WHERE loop_id=? AND status=? "
            "ORDER BY created_at DESC",
            (loop_id, status),
        ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = dict(r)
        d["source_urls"] = json.loads(d.pop("source_urls_json"))
        out.append(d)
    return out


def update_strategy_proposal_status(
    conn: sqlite3.Connection, *, proposal_id: str, status: str,
) -> bool:
    """Set proposal status. Returns True if a row was updated."""
    cur = conn.execute(
        "UPDATE strategy_proposals SET status=? WHERE id=?",
        (status, proposal_id),
    )
    return cur.rowcount > 0


def upsert_loop_iteration(
    conn: sqlite3.Connection,
    *,
    loop_id: str,
    iter_n: int,
    iter_research_trace_json: str | None = None,
    selector_steps_used: int | None = None,
    selector_tools_called_json: str | None = None,
) -> None:
    """Insert or update a loop_iterations row. Used by agentic_selector for telemetry."""
    conn.execute(
        """
        INSERT INTO loop_iterations
            (loop_id, iter_n, iter_research_trace_json, selector_steps_used, selector_tools_called_json)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(loop_id, iter_n) DO UPDATE SET
            iter_research_trace_json = COALESCE(excluded.iter_research_trace_json, iter_research_trace_json),
            selector_steps_used = COALESCE(excluded.selector_steps_used, selector_steps_used),
            selector_tools_called_json = COALESCE(excluded.selector_tools_called_json, selector_tools_called_json)
        """,
        (loop_id, iter_n, iter_research_trace_json, selector_steps_used, selector_tools_called_json),
    )
