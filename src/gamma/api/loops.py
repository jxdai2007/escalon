"""FastAPI routes for /api/loops/*. Spec §9."""

from __future__ import annotations

import json
import os
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from ..loop.background import halt_loop as _halt_loop
from ..loop.background import is_running, start_in_background
from ..loop.config import LoopConfig
from ..loop.storage import (
    get_events_since,
    init_schema,
    insert_loop,
    load_lineage_nodes,
)

router = APIRouter(prefix="/api/loops", tags=["loops"])


def _conn() -> sqlite3.Connection:
    path = os.environ.get("GAMMA_DB_PATH", "gamma.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    return conn


class CreateLoopResponse(BaseModel):
    loop_id: str


@router.post("", response_model=CreateLoopResponse)
async def create_loop(cfg: LoopConfig) -> CreateLoopResponse:
    loop_id = uuid4().hex
    conn = _conn()
    try:
        insert_loop(
            conn, loop_id=loop_id, agent_id=cfg.agent.spec.agent_id,
            mode=cfg.mode, budget_json=cfg.budget.model_dump_json(),
            continues_from_loop_id=None,
        )
    finally:
        conn.close()
    return CreateLoopResponse(loop_id=loop_id)


@router.get("/{loop_id}/tree")
async def get_tree(loop_id: str) -> dict:
    conn = _conn()
    try:
        rows = load_lineage_nodes(conn, loop_id=loop_id)
        if not rows:
            raise HTTPException(status_code=404, detail="loop not found")
        return {
            "loop_id": loop_id,
            "nodes": [
                {
                    "id": r["id"],
                    "parent_id": r["parent_id"],
                    "score": r["score"],
                    "delta_from_parent": r["delta_from_parent"],
                    "strategy": r["strategy"],
                    "target": r["target"],
                    "accepted": bool(r["accepted"]),
                    "layer": r["layer"],
                    "source": r["source"],
                    "failure_reason": r["failure_reason"],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


@router.get("/{loop_id}/result")
async def get_result(loop_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT halt_reason, halted_at FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        if row["halt_reason"] is None:
            raise HTTPException(status_code=409, detail="loop still running")
        nodes = load_lineage_nodes(conn, loop_id=loop_id)
        accepted = [n for n in nodes if bool(n["accepted"])]
        best = max(accepted, key=lambda n: n["layer"]) if accepted else None
        return {
            "loop_id": loop_id,
            "halt_reason": row["halt_reason"],
            "halted_at": row["halted_at"],
            "current_best": dict(best) if best else None,
        }
    finally:
        conn.close()


@router.get("/{loop_id}/events")
async def stream_events(
    loop_id: str,
    since: int = Query(0, ge=0),
    replay_only: int = Query(0, description="1 = replay stored + stop; 0 = long-poll (v1)"),
):
    async def _stream():
        conn = _conn()
        try:
            events = get_events_since(conn, loop_id=loop_id, since_sequence_id=since)
            for e in events:
                yield {
                    "data": json.dumps({
                        "sequence_id": e["sequence_id"],
                        "ts": e["ts"],
                        "kind": e["kind"],
                        **e["data"],
                    }),
                }
            # Long-poll mode deferred — replay-only closes stream after sending stored events.
        finally:
            conn.close()

    return EventSourceResponse(_stream())


@router.get("")
async def list_loops(
    limit: int = Query(50, ge=1, le=200),
    status: str | None = Query(None),
) -> dict:
    conn = _conn()
    try:
        status_sql = ""
        if status == "running":
            status_sql = "WHERE halt_reason IS NULL"
        elif status == "halted":
            status_sql = "WHERE halt_reason IS NOT NULL AND halt_reason != 'plateau'"
        elif status == "plateau":
            status_sql = "WHERE halt_reason = 'plateau'"

        loop_rows = conn.execute(
            f"SELECT id, agent_id, mode, started_at, halt_reason, halted_at "  # noqa: S608
            f"FROM loops {status_sql} "
            f"ORDER BY started_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

        out: list[dict] = []
        for lr in loop_rows:
            nodes = conn.execute(
                "SELECT id, score, delta_from_parent, accepted, layer, parent_id "
                "FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
                (lr["id"],),
            ).fetchall()
            if not nodes:
                continue
            baseline = nodes[0]["score"]
            accepted_nodes = [n for n in nodes if n["accepted"]]
            best = accepted_nodes[-1]["score"] if accepted_nodes else baseline
            delta = best - baseline
            score_by_layer = [n["score"] for n in accepted_nodes]
            layers = accepted_nodes[-1]["layer"] if accepted_nodes else 0
            iters = sum(1 for n in nodes if n["parent_id"] is not None)

            if lr["halt_reason"] is None:
                status_val = "running"
            elif lr["halt_reason"] == "plateau":
                status_val = "plateau"
            else:
                status_val = "halted"

            out.append({
                "id": lr["id"],
                "name": None,
                "agent_archetype": _archetype_for(lr["agent_id"]),
                "status": status_val,
                "baseline_score": baseline,
                "best_score": best,
                "delta": delta,
                "layers": layers,
                "iters": iters,
                "started_at": lr["started_at"],
                "halt_reason": lr["halt_reason"],
                "score_by_layer": score_by_layer,
            })
        return {"loops": out}
    finally:
        conn.close()


@router.get("/{loop_id}/nodes/{node_id}")
async def get_node(loop_id: str, node_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT * FROM lineage_nodes WHERE loop_id=? AND id=?",
            (loop_id, node_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="node not found")
        trace_rows = conn.execute(
            "SELECT input_json, output, trace_json, rubric_score FROM traces "
            "WHERE lineage_node_id=? ORDER BY rubric_score ASC LIMIT 3",
            (node_id,),
        ).fetchall()
        worst_traces = [
            {
                "input": json.loads(t["input_json"]),
                "output": t["output"],
                "rubric_score": t["rubric_score"],
            }
            for t in trace_rows
        ]
        return {
            "id": row["id"],
            "parent_id": row["parent_id"],
            "score": row["score"],
            "delta_from_parent": row["delta_from_parent"],
            "strategy": row["strategy"],
            "target": row["target"],
            "rationale": row["rationale"],
            "source": row["source"],
            "failure_reason": row["failure_reason"],
            "accepted": bool(row["accepted"]),
            "layer": row["layer"],
            "diff_from_parent": json.loads(row["diff_json"]),
            "per_criterion_scores": json.loads(row["per_criterion_json"]),
            "worst_traces": worst_traces,
        }
    finally:
        conn.close()


@router.post("/{loop_id}/start")
async def start_loop(loop_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
    finally:
        conn.close()

    db_path = os.environ.get("GAMMA_DB_PATH", "gamma.db")
    started = start_in_background(loop_id, db_path)
    return {"started": started, "already_running": not started and is_running(loop_id)}


@router.post("/{loop_id}/halt")
async def halt_loop_endpoint(loop_id: str) -> dict:
    """Halt a running loop. Idempotent — always marks halted in DB regardless of task state."""
    conn = _conn()
    try:
        row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
    finally:
        conn.close()

    _halt_loop(loop_id)  # cancel task if running (no-op if not)

    conn = _conn()
    try:
        from ..loop.storage import set_loop_halted
        set_loop_halted(conn, loop_id=loop_id, halt_reason="user")
    finally:
        conn.close()

    return {"halted": True}


@router.post("/estimate-cost")
async def estimate_cost(cfg: LoopConfig) -> dict:
    """Rough pre-flight cost estimate for wizard step 3. Spec §10."""
    per_iter_mean = 0.40
    expected_iters = cfg.budget.max_iterations or 10
    expected = per_iter_mean * expected_iters
    return {
        "low": expected * 0.6,
        "expected": expected,
        "high": expected * 1.5,
        "per_iter_mean": per_iter_mean,
    }


def _archetype_for(agent_id: str) -> str:
    return {
        "humor": "solo",
        "coder": "multi-agent",
        "rag": "tool-heavy",
    }.get(agent_id, "solo")
