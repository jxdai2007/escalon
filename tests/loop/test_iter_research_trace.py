"""loop_iterations table + upsert helper (FOXTROT — Plan Task 2)."""
from __future__ import annotations
import sqlite3
from escalon.loop.storage import init_schema, upsert_loop_iteration


def test_loop_iterations_table_exists(tmp_path):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    cols = {c["name"] for c in conn.execute("PRAGMA table_info(loop_iterations)").fetchall()}
    assert {"loop_id", "iter_n", "iter_research_trace_json",
            "selector_steps_used", "selector_tools_called_json"}.issubset(cols)


def test_upsert_loop_iteration_insert(tmp_path):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    upsert_loop_iteration(
        conn, loop_id="L1", iter_n=1,
        iter_research_trace_json='{"q":[]}', selector_steps_used=5,
        selector_tools_called_json='{"arxiv":2}',
    )
    row = conn.execute("SELECT * FROM loop_iterations WHERE loop_id='L1' AND iter_n=1").fetchone()
    assert row is not None
    assert row["selector_steps_used"] == 5


def test_upsert_loop_iteration_update_partial(tmp_path):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    upsert_loop_iteration(conn, loop_id="L1", iter_n=1,
                           iter_research_trace_json='{"first":true}',
                           selector_steps_used=3, selector_tools_called_json=None)
    upsert_loop_iteration(conn, loop_id="L1", iter_n=1,
                           iter_research_trace_json=None,
                           selector_steps_used=None,
                           selector_tools_called_json='{"updated":true}')
    row = conn.execute("SELECT * FROM loop_iterations WHERE loop_id='L1' AND iter_n=1").fetchone()
    assert row["iter_research_trace_json"] == '{"first":true}'  # preserved
    assert row["selector_steps_used"] == 3  # preserved
    assert row["selector_tools_called_json"] == '{"updated":true}'  # updated
