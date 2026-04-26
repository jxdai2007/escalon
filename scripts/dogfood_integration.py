"""Full-pipeline smoke test per reference agent with real LLMs.

Usage:
    python scripts/dogfood_integration.py --agent humor
    python scripts/dogfood_integration.py --agent coder
    python scripts/dogfood_integration.py --agent rag

Uses real pipeline (not mock). Writes to a tmp SQLite so dev DB untouched.
Budget: $2/agent, 2 iters, 300s wall.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from escalon.loop.background import _run_real_pipeline
from escalon.loop.storage import init_schema, insert_loop


async def main() -> int:
    load_dotenv()

    p = argparse.ArgumentParser()
    p.add_argument("--agent", default="humor", choices=["humor", "coder", "rag"])
    args = p.parse_args()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    # Tmp DB so we don't pollute dev state
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    os.environ["ESCALON_DB_PATH"] = db_path
    os.environ["ESCALON_MAX_TOTAL_USD_PER_LOOP"] = "3.0"     # slightly above per-loop cap

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    loop_id = f"dogfood-{args.agent}"
    insert_loop(
        conn, loop_id=loop_id, agent_id=args.agent, mode="one_shot",
        budget_json=json.dumps({
            "max_iterations": 2,
            "max_cost_usd": 2.0,
            "max_wall_seconds": 900,
            "plateau_patience": None,
        }),
        continues_from_loop_id=None,
    )
    conn.close()

    print(f"Starting real pipeline: agent={args.agent}, loop_id={loop_id}")
    print(f"  DB: {db_path}")
    print(f"  Budget: 2 iters, $2, 900s")
    print()

    await _run_real_pipeline(loop_id, db_path)
    print("\nPipeline done. Inspecting results...")

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row

    nodes = conn.execute(
        "SELECT id, score, delta_from_parent, accepted, layer, strategy, target "
        "FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        (loop_id,),
    ).fetchall()
    events = conn.execute(
        "SELECT kind FROM events WHERE loop_id=? ORDER BY sequence_id ASC",
        (loop_id,),
    ).fetchall()
    loop_row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", (loop_id,)).fetchone()
    conn.close()

    print(f"\nLineage nodes ({len(nodes)}):")
    for n in nodes:
        print(f"  {n['id']} score={n['score']:.3f} delta={n['delta_from_parent']:+.3f} "
              f"accepted={bool(n['accepted'])} layer={n['layer']} strategy={n['strategy']} target={n['target']}")

    kinds = [e["kind"] for e in events]
    print(f"\nEvents ({len(kinds)}): {kinds}")
    print(f"\nHalt reason: {loop_row['halt_reason']}")

    Path(db_path).unlink(missing_ok=True)

    if len(nodes) < 1:
        print("FAIL: no lineage nodes")
        return 1
    if "baseline_scored" not in kinds:
        print("FAIL: baseline_scored not emitted")
        return 1
    if "iteration_start" not in kinds:
        print("FAIL: iteration_start not emitted (loop body never ran)")
        return 1

    print("\nOK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
