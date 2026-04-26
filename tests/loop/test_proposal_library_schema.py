"""Schema test for proposal_library table (Task 1)."""
from __future__ import annotations

import sqlite3

from escalon.loop.storage import init_schema


def test_proposal_library_table_exists(tmp_path):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='proposal_library'"
    ).fetchone()
    assert row is not None, "proposal_library table missing"

    cols = {c["name"]: c for c in conn.execute("PRAGMA table_info(proposal_library)").fetchall()}
    expected = {"loop_id", "name", "description", "plan_json", "source_urls_json",
                "rationale", "created_at", "pick_count", "win_count"}
    assert expected.issubset(cols.keys()), f"missing cols: {expected - cols.keys()}"

    # PRIMARY KEY (loop_id, name)
    pk_cols = [c["name"] for c in cols.values() if c["pk"]]
    assert set(pk_cols) == {"loop_id", "name"}, f"primary key wrong: {pk_cols}"
