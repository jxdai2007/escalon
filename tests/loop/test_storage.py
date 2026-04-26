"""Tests for SQLite storage. Spec §7."""

from __future__ import annotations

from escalon.loop.events import Event
from escalon.loop.storage import (
    get_events_since,
    init_schema,
    insert_event,
    insert_lineage_node,
    insert_loop,
    load_lineage_nodes,
)


def test_init_schema_idempotent(tmp_db):
    """Schema initialization should be idempotent."""
    init_schema(tmp_db)
    init_schema(tmp_db)
    rows = tmp_db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    names = {r["name"] for r in rows}
    assert {"loops", "lineage_nodes", "events", "traces"} <= names


def test_insert_loop_roundtrip(tmp_db):
    """Insert and retrieve a loop."""
    insert_loop(
        tmp_db,
        loop_id="L1",
        agent_id="humor",
        mode="one_shot",
        budget_json='{"max_iterations":5}',
        continues_from_loop_id=None,
    )
    row = tmp_db.execute("SELECT * FROM loops WHERE id=?", ("L1",)).fetchone()
    assert row["id"] == "L1"
    assert row["agent_id"] == "humor"
    assert row["mode"] == "one_shot"


def test_insert_and_replay_events(tmp_db):
    """Insert events and retrieve them since a sequence_id."""
    insert_loop(
        tmp_db,
        loop_id="L1",
        agent_id="a",
        mode="one_shot",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    for i in range(5):
        ev = Event(
            loop_id="L1",
            sequence_id=i + 1,
            kind="iteration_start",
            data={"iter": i + 1, "parent_version_id": "v0"},
        )
        insert_event(tmp_db, ev)
    events = get_events_since(tmp_db, loop_id="L1", since_sequence_id=2)
    assert [e["sequence_id"] for e in events] == [3, 4, 5]
    assert all(e["kind"] == "iteration_start" for e in events)


def test_lineage_nodes_roundtrip(tmp_db):
    """Insert and retrieve lineage nodes."""
    insert_loop(
        tmp_db,
        loop_id="L1",
        agent_id="a",
        mode="one_shot",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        tmp_db,
        loop_id="L1",
        node_id="v0",
        parent_id=None,
        version_json='{"id":"v0","spec":{},"score":0.5,"layer":0}',
        score=0.5,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source="root",
        failure_reason=None,
        accepted=1,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
    )
    loaded = load_lineage_nodes(tmp_db, loop_id="L1")
    assert len(loaded) == 1
    assert loaded[0]["id"] == "v0"
    assert loaded[0]["score"] == 0.5
    assert loaded[0]["source"] == "root"
