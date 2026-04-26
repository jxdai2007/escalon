"""Agent export routes — spec §5.

Exposes:
  GET /api/loops/{loop_id}/spec.json        — raw AgentSpec dict
  GET /api/loops/{loop_id}/export.py        — single-file Python export
  GET /api/loops/{loop_id}/export.mcp.json  — MCP server config for npx @escalon/agent
"""
from __future__ import annotations

import json
import os
import sqlite3

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from ..loop.storage import init_schema

router = APIRouter(prefix="/api/loops", tags=["export"])


def _conn() -> sqlite3.Connection:
    path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    return conn


def _load_spec_dict(loop_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, f"loop {loop_id} not found")
        if not row["agent_spec_json"]:
            raise HTTPException(404, f"loop {loop_id} has no agent_spec yet")
        return json.loads(row["agent_spec_json"])
    finally:
        conn.close()


def _load_loop_for_export(loop_id: str) -> tuple[dict, float, float]:
    """Return (spec_dict, winner_score, baseline_score). 404 if loop or spec missing."""
    conn = _conn()
    try:
        loop = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if loop is None:
            raise HTTPException(404, f"loop {loop_id} not found")
        if not loop["agent_spec_json"]:
            raise HTTPException(404, f"loop {loop_id} has no agent_spec yet")
        # winner = highest accepted lineage score
        winner_row = conn.execute(
            "SELECT score FROM lineage_nodes WHERE loop_id=? AND accepted=1 "
            "ORDER BY score DESC LIMIT 1", (loop_id,),
        ).fetchone()
        baseline_row = conn.execute(
            "SELECT score FROM lineage_nodes WHERE loop_id=? AND parent_id IS NULL "
            "AND strategy IS NULL ORDER BY ts ASC LIMIT 1", (loop_id,),
        ).fetchone()
    finally:
        conn.close()
    spec = json.loads(loop["agent_spec_json"])
    winner = float(winner_row["score"]) if winner_row else 0.0
    baseline = float(baseline_row["score"]) if baseline_row else winner
    return spec, winner, baseline


@router.get("/{loop_id}/spec.json")
def get_spec_json(loop_id: str) -> JSONResponse:
    spec = _load_spec_dict(loop_id)
    return JSONResponse(content=spec)


@router.get("/{loop_id}/export.py", response_class=PlainTextResponse)
def export_python(loop_id: str) -> PlainTextResponse:
    from ..export.codegen import render_python_export
    spec, score, baseline = _load_loop_for_export(loop_id)
    body = render_python_export(spec=spec, loop_id=loop_id, score=score, baseline_score=baseline)
    fname = f"{spec.get('agent_id', 'agent')}.py"
    return PlainTextResponse(
        content=body,
        media_type="text/x-python",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/{loop_id}/export")
def export_zip(loop_id: str) -> Response:
    """Build a self-contained handoff zip for the loop.

    Contains: README.md, agent_spec.json, winning_prompts.json, lineage.json,
    judge_votes.json, rubric.json, calibration.json, invoke.py.
    """
    from ..export.codegen import build_export_zip
    conn = _conn()
    try:
        try:
            payload = build_export_zip(conn=conn, loop_id=loop_id)
        except KeyError as e:
            raise HTTPException(404, str(e)) from e
    finally:
        conn.close()
    short = loop_id[:8] if loop_id else "agent"
    fname = f"escalon-{short}.zip"
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{loop_id}/export.mcp.json")
def export_mcp_config(loop_id: str) -> JSONResponse:
    """Return a Claude Desktop / MCP-compatible server config snippet.

    The caller saves the AgentSpec JSON separately (via spec.json), then
    references it as the first argument to `escalon-agent`.
    """
    spec = _load_spec_dict(loop_id)
    agent_id = spec.get("agent_id", loop_id)
    config = {
        "mcpServers": {
            agent_id: {
                "command": "npx",
                "args": ["-y", "@escalon/agent", f"{agent_id}.json"],
                "env": {
                    "ANTHROPIC_API_KEY": "${ANTHROPIC_API_KEY}",
                    "OPENAI_API_KEY": "${OPENAI_API_KEY}",
                    "OPENROUTER_API_KEY": "${OPENROUTER_API_KEY}",
                },
            }
        }
    }
    return JSONResponse(content=config)
