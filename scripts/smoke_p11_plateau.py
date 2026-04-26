"""Inject a fake `rubric_evolution_pending` event for a given loop_id.

Used by Phase 11 manual smoke (plan §Phase 8 Task 14 Step 4) to exercise
the PlateauModal without waiting for a real plateau to form.

Usage:
    uv run python scripts/smoke_p11_plateau.py <loop_id>
"""

from __future__ import annotations

import json
import sqlite3
import sys
import os
from datetime import UTC, datetime


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: smoke_p11_plateau.py <loop_id>", file=sys.stderr)
        return 2

    loop_id = sys.argv[1]
    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.sqlite")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    seq = conn.execute(
        "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
        (loop_id,),
    ).fetchone()[0]
    payload = {
        "proposed_rubric": {
            "criteria": [
                {"name": "humor", "description": "is it funny", "weight": 0.5},
                {"name": "darkness", "description": "no cruelty", "weight": 0.5},
            ],
        },
        "rationale": "plateau pressure 3 — radical proposal",
        "trigger": "plateau",
    }
    conn.execute(
        "INSERT INTO events(loop_id, sequence_id, ts, kind, data_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            loop_id,
            seq,
            datetime.now(UTC).isoformat(),
            "rubric_evolution_pending",
            json.dumps(payload),
        ),
    )
    conn.commit()
    print(f"injected pending event seq={seq} for loop_id={loop_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
