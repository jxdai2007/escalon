"""FastAPI routes for /api/loops/*. Spec §9."""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..loop.background import halt_loop as _halt_loop
from ..loop.background import is_running, start_in_background
from ..loop.config import Budget, LoopConfig
from ..loop.events import Event
from ..loop.storage import (
    get_baseline_node,
    get_events_since,
    init_schema,
    insert_event,
    insert_loop,
    load_lineage_nodes,
    update_loop_eval_batch,
    update_loop_rubric,
)

router = APIRouter(prefix="/api/loops", tags=["loops"])


# ─── Wizard config (frontend shape) ──────────────────────────────────────
# The wizard posts a flatter shape. We translate to the internal LoopConfig
# at handler entry. Both shapes are accepted on POST /api/loops — old tests
# sending {agent, eval_batch, rubric, ...} still pass.

class WizardSource(BaseModel):
    kind: Literal["reference", "code", "describe", "spec_json"]
    agent_id: str | None = None
    code: str | None = None
    description: str | None = None
    block_prompt: str | None = None        # T1.1: pre-inferred or user-edited; if None, pipeline infers
    model: str | None = None               # optional model override
    spec_json_content: str | None = None  # T2.1: raw AgentSpec JSON from user paste


class WizardEvalSource(BaseModel):
    kind: Literal["dataset", "manual"]
    dataset_id: str | None = None
    rows: list[dict] | None = None


class WizardBudget(BaseModel):
    usd_cap: float
    max_iters: int
    parallel: int = 1


class CalibrationItem(BaseModel):
    input: str
    output: str
    scores: dict[str, float]


class WizardLoopConfig(BaseModel):
    name: str
    agent_archetype: str
    task_description: str
    source: WizardSource
    eval_source: WizardEvalSource
    strategies: list[str] = Field(default_factory=list)
    budget: WizardBudget
    style_examples: list[str] | None = None
    bad_examples: list[str] | None = None
    values_text: str | None = None
    calibration_set: list[CalibrationItem] | None = None
    rubric: dict | None = None
    models: dict | None = None


def _conn() -> sqlite3.Connection:
    path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    return conn


class CreateLoopResponse(BaseModel):
    loop_id: str


def _resolve_loop_inputs(body: dict[str, Any]) -> dict[str, Any]:
    """Accept either internal LoopConfig or WizardLoopConfig.

    Returns a dict ready to pass to insert_loop as **kwargs (minus loop_id and continues_from_loop_id).
    """
    if isinstance(body.get("agent"), dict):
        # Legacy internal LoopConfig — preserved for back-compat with old tests.
        cfg = LoopConfig.model_validate(body)
        return {
            "agent_id": cfg.agent.spec.agent_id,
            "mode": cfg.mode,
            "budget_json": cfg.budget.model_dump_json(),
            "bakeoff_id": body.get("bakeoff_id"),
        }

    if "source" not in body or "budget" not in body:
        # Bakeoff-linked shorthand: task_description + optional name + bakeoff_id + models.
        # Used by the unified wizard when creating a loop from an existing bake-off.
        if body.get("bakeoff_id") or body.get("task_description"):
            default_budget = Budget(max_iterations=10, max_cost_usd=5.0)
            models_json = json.dumps(body["models"]) if body.get("models") else None
            return {
                "agent_id": "solo_generic",
                "mode": "one_shot",
                "budget_json": default_budget.model_dump_json(),
                "name": body.get("name"),
                "task_description": body.get("task_description"),
                "agent_spec_json": None,
                "eval_batch_json": None,
                "strategies_json": None,
                "rubric_json": json.dumps(body["rubric"]) if body.get("rubric") else None,
                "models_json": models_json,
                "style_examples_json": None,
                "bad_examples_json": None,
                "values_text": None,
                "calibration_set_json": None,
                "bakeoff_id": body.get("bakeoff_id"),
            }
        raise HTTPException(
            status_code=422,
            detail="loop config must include either `agent` (internal) or `source`+`budget` (wizard)",
        )

    wcfg = WizardLoopConfig.model_validate(body)
    budget = Budget(
        max_iterations=wcfg.budget.max_iters,
        max_cost_usd=wcfg.budget.usd_cap,
    )

    # Decide agent_id: reference loops preserve the legacy agent_id;
    # describe/code loops always use the generic-solo runner key.
    if wcfg.source.kind == "reference" and wcfg.source.agent_id:
        agent_id = wcfg.source.agent_id
        agent_spec_json = None  # legacy path — pipeline resolves spec at runtime
    elif wcfg.source.kind == "spec_json" and wcfg.source.spec_json_content:
        from ..agents.generic_solo import (
            spec_from_dict,
            GENERIC_SOLO_AGENT_ID,
            GENERIC_PIPELINE_AGENT_ID,
        )
        try:
            spec_dict = json.loads(wcfg.source.spec_json_content)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail=f"spec_json_content is not valid JSON: {exc}") from exc
        blocks = spec_dict.get("blocks", [])
        agent_id = GENERIC_PIPELINE_AGENT_ID if len(blocks) > 1 else GENERIC_SOLO_AGENT_ID
        agent_spec_json = wcfg.source.spec_json_content
    else:
        # kind in ("describe", "code") — distinct "code" handling deferred to T3
        # (Python-source paste with sandboxed exec). Both share the solo_generic
        # runner key for now; T3 will branch here on kind.
        agent_id = "solo_generic"
        if wcfg.source.block_prompt:
            from ..agents.generic_solo import build_generic_solo_spec, spec_to_dict
            style = wcfg.style_examples or []
            spec = build_generic_solo_spec(
                task_description=wcfg.task_description,
                block_prompt=wcfg.source.block_prompt,
                model=wcfg.source.model,
                style_examples=style,
            )
            agent_spec_json = json.dumps(spec_to_dict(spec))
        else:
            agent_spec_json = None  # pipeline infers at start (Task 10)

    eval_batch_json = None
    if wcfg.eval_source.kind == "manual" and wcfg.eval_source.rows:
        eval_batch_json = json.dumps(wcfg.eval_source.rows)

    return {
        "agent_id": agent_id,
        "mode": "one_shot",
        "budget_json": budget.model_dump_json(),
        "name": wcfg.name,
        "task_description": wcfg.task_description,
        "agent_spec_json": agent_spec_json,
        "eval_batch_json": eval_batch_json,
        "strategies_json": json.dumps(wcfg.strategies) if wcfg.strategies else None,
        "rubric_json": json.dumps(wcfg.rubric) if wcfg.rubric else None,
        "models_json": json.dumps(wcfg.models) if wcfg.models else None,
        "style_examples_json": json.dumps(wcfg.style_examples) if wcfg.style_examples else None,
        "bad_examples_json": json.dumps(wcfg.bad_examples) if wcfg.bad_examples else None,
        "values_text": wcfg.values_text,
        "calibration_set_json": (
            json.dumps([c.model_dump() for c in wcfg.calibration_set])
            if wcfg.calibration_set else None
        ),
        "bakeoff_id": body.get("bakeoff_id"),
    }


@router.post("", response_model=CreateLoopResponse)
async def create_loop(body: dict[str, Any] = Body(...)) -> CreateLoopResponse:
    fields = _resolve_loop_inputs(body)
    loop_id = uuid4().hex
    conn = _conn()
    try:
        insert_loop(conn, loop_id=loop_id, continues_from_loop_id=None, **fields)

        # If bakeoff_id supplied, copy rubric + accepted tasks from that bake-off.
        # Failure is non-fatal: if bakeoff is not found we log and continue so that
        # the loop is still created (useful in tests and when bakeoff is deferred).
        if body.get("bakeoff_id"):
            try:
                import logging
                from pathlib import Path
                from ..bakeoff.storage import BakeoffStorage
                bstor = BakeoffStorage(Path(os.environ.get("ESCALON_BAKEOFF_DB_PATH", "data/bakeoff.db")))
                bakeoff = bstor.get_bakeoff(body["bakeoff_id"])
                if bakeoff is not None:
                    accepted_tasks = [t for t in bakeoff.tasks if t.accepted]
                    if accepted_tasks:
                        update_loop_eval_batch(
                            conn, loop_id=loop_id,
                            eval_batch_json=json.dumps([t.model_dump() for t in accepted_tasks]),
                        )
                    if accepted_tasks and getattr(accepted_tasks[0], "rubric", None):
                        update_loop_rubric(
                            conn, loop_id=loop_id,
                            rubric_json=json.dumps(accepted_tasks[0].rubric.model_dump()),
                        )
            except Exception:
                logging.getLogger(__name__).warning(
                    "bakeoff copy skipped for bakeoff_id=%s", body["bakeoff_id"], exc_info=True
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
            # Loop may exist but have no baseline node yet (just-created, pre-pipeline).
            # Distinguish "loop unknown" (404) from "loop empty" (200 with empty nodes)
            # so the viewer can show a "waiting for baseline" state instead of "not found".
            row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="loop not found")
            return {"loop_id": loop_id, "nodes": []}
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
                    # Metric atoms
                    "tokens_in_total": r["tokens_in_total"],
                    "tokens_out_total": r["tokens_out_total"],
                    "reasoning_tokens_total": r["reasoning_tokens_total"],
                    "cost_usd": r["cost_usd"],
                    "latency_ms_p50": r["latency_ms_p50"],
                    "latency_ms_p95": r["latency_ms_p95"],
                    "turns_avg": r["turns_avg"],
                    "tool_turns_avg": r["tool_turns_avg"],
                    "n_samples": r["n_samples"],
                    "score_ci_low": r["score_ci_low"],
                    "score_ci_high": r["score_ci_high"],
                    "score_std": r["score_std"],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


@router.get("/{loop_id}/metrics")
async def get_metrics(loop_id: str) -> dict:
    """Return aggregated metrics for a loop — SUMs across all lineage variants
    and surfaces agentic-selector telemetry (Tango fix)."""
    import json as _json
    conn = _conn()
    try:
        loop_row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if loop_row is None:
            raise HTTPException(status_code=404, detail="loop not found")

        # Aggregate across ALL lineage nodes
        agg = conn.execute(
            """
            SELECT
                COALESCE(SUM(tokens_in_total), 0)        AS tokens_in_total,
                COALESCE(SUM(tokens_out_total), 0)       AS tokens_out_total,
                COALESCE(SUM(reasoning_tokens_total), 0) AS reasoning_tokens_total,
                COALESCE(SUM(cost_usd), 0.0)             AS cost_usd,
                COUNT(*)                                  AS n_variants
            FROM lineage_nodes
            WHERE loop_id = ?
            """,
            (loop_id,),
        ).fetchone()

        # Latency percentiles — pull all p50/p95 sample values, compute mean across variants
        lat_rows = conn.execute(
            "SELECT latency_ms_p50, latency_ms_p95 FROM lineage_nodes "
            "WHERE loop_id = ? AND latency_ms_p50 IS NOT NULL",
            (loop_id,),
        ).fetchall()
        if lat_rows:
            avg_p50 = sum(r["latency_ms_p50"] for r in lat_rows) // max(len(lat_rows), 1)
            avg_p95 = sum(r["latency_ms_p95"] or 0 for r in lat_rows) // max(len(lat_rows), 1)
        else:
            avg_p50 = avg_p95 = 0

        # Score CI — read from baseline node (existing behavior; the score_std/CI is
        # specifically about baseline noise, not aggregate)
        node = get_baseline_node(conn, loop_id=loop_id)
        if node is not None:
            n_samples = node["n_samples"] or 0
            score_ci_low = node["score_ci_low"] or 0.0
            score_ci_high = node["score_ci_high"] or 0.0
            score_std = node["score_std"] or 0.0
            turns_avg = node["turns_avg"] or 0.0
            tool_turns_avg = node["tool_turns_avg"] or 0.0
        else:
            n_samples = score_ci_low = score_ci_high = score_std = 0
            turns_avg = tool_turns_avg = 0.0

        # Best score across all variants (for delta vs baseline)
        best_row = conn.execute(
            "SELECT MAX(score) AS best, COUNT(*) AS n FROM lineage_nodes WHERE loop_id = ?",
            (loop_id,),
        ).fetchone()
        best_score = best_row["best"] if best_row and best_row["best"] is not None else 0.0

        # Baseline score + per-sample tokens/turns (root node).
        # Per-sample = (tokens_in + tokens_out) / n_samples; None if either is null/zero
        # so the frontend renders an em-dash instead of a misleading 0.
        baseline_row = conn.execute(
            "SELECT score, tokens_in_total, tokens_out_total, n_samples, turns_avg "
            "FROM lineage_nodes WHERE loop_id = ? AND parent_id IS NULL LIMIT 1",
            (loop_id,),
        ).fetchone()
        baseline_score = baseline_row["score"] if baseline_row else 0.0
        baseline_tokens_per_sample = _per_sample_tokens(baseline_row)
        baseline_turns_avg_field: float | None = (
            baseline_row["turns_avg"] if baseline_row and baseline_row["turns_avg"] is not None else None
        )

        # Winning node: accepted-spine node (parent_id NOT NULL → exclude baseline)
        # with the highest score. If no descendant has been accepted yet, optimized
        # fields stay None so "savings vs baseline" reads as em-dash, not 0.
        winner_row = conn.execute(
            "SELECT score, tokens_in_total, tokens_out_total, n_samples, turns_avg "
            "FROM lineage_nodes "
            "WHERE loop_id = ? AND parent_id IS NOT NULL AND accepted = 1 "
            "ORDER BY score DESC LIMIT 1",
            (loop_id,),
        ).fetchone()
        optimized_tokens_per_sample = _per_sample_tokens(winner_row)
        optimized_turns_avg_field: float | None = (
            winner_row["turns_avg"] if winner_row and winner_row["turns_avg"] is not None else None
        )

        # Selector telemetry from loop_iterations (Foxtrot's table)
        selector_rows = conn.execute(
            "SELECT iter_n, selector_steps_used, selector_tools_called_json "
            "FROM loop_iterations WHERE loop_id = ? ORDER BY iter_n",
            (loop_id,),
        ).fetchall()
        total_selector_steps = sum((r["selector_steps_used"] or 0) for r in selector_rows)
        merged_tools: dict[str, int] = {}
        for r in selector_rows:
            if not r["selector_tools_called_json"]:
                continue
            try:
                d = _json.loads(r["selector_tools_called_json"])
                for k, v in d.items():
                    merged_tools[k] = merged_tools.get(k, 0) + int(v)
            except Exception:
                pass

        # Compositions discovered (proposal_library)
        comp_row = conn.execute(
            "SELECT COUNT(*) AS n FROM proposal_library WHERE loop_id = ?",
            (loop_id,),
        ).fetchone()
        compositions_discovered = comp_row["n"] if comp_row else 0

        # Iter count
        iters_row = conn.execute(
            "SELECT COUNT(*) AS n FROM loop_iterations WHERE loop_id = ?",
            (loop_id,),
        ).fetchone()
        n_iters = iters_row["n"] if iters_row else 0

        return {
            "loop_id": loop_id,
            "tokens_in_total": agg["tokens_in_total"],
            "tokens_out_total": agg["tokens_out_total"],
            "reasoning_tokens_total": agg["reasoning_tokens_total"],
            "cost_usd": float(agg["cost_usd"]),
            "latency_ms_p50": int(avg_p50),
            "latency_ms_p95": int(avg_p95),
            "turns_avg": turns_avg,
            "tool_turns_avg": tool_turns_avg,
            "n_samples": n_samples,
            "score_ci_low": score_ci_low,
            "score_ci_high": score_ci_high,
            "score_std": score_std,
            # NEW (Tango)
            "baseline_score": float(baseline_score),
            "best_score": float(best_score),
            "score_delta": float(best_score - baseline_score),
            "n_variants": agg["n_variants"],
            "n_iters": n_iters,
            "selector_steps_total": total_selector_steps,
            "selector_tools_called": merged_tools,
            "compositions_discovered": compositions_discovered,
            # Savings UI (live + frozen dashboards): per-sample tokens & turns_avg
            # for baseline vs winner. None when data is absent so the UI shows "—".
            "baseline_tokens_per_sample": baseline_tokens_per_sample,
            "optimized_tokens_per_sample": optimized_tokens_per_sample,
            "baseline_turns_avg": baseline_turns_avg_field,
            "optimized_turns_avg": optimized_turns_avg_field,
        }
    finally:
        conn.close()


def _per_sample_tokens(row: sqlite3.Row | None) -> float | None:
    """Compute (tokens_in + tokens_out) / n_samples for a lineage_nodes row.

    Returns None if the row is missing, either token column is null, or n_samples
    is null/zero. Frontend renders None as an em-dash (no misleading zero).
    """
    if row is None:
        return None
    tin = row["tokens_in_total"]
    tout = row["tokens_out_total"]
    n = row["n_samples"]
    if tin is None or tout is None or not n:
        return None
    return (tin + tout) / n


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


@router.get("/{loop_id}/blocks")
async def get_loop_blocks(loop_id: str) -> dict:
    """Return the list of block ids declared in the loop's AgentSpec.

    Used by the viewer to render dynamic target chips (replacing the legacy
    hardcoded planner/coder/tester list). Spec §4.11.
    """
    import json as _json

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        spec = _json.loads(row["agent_spec_json"] or "{}")
        blocks = spec.get("blocks") or []
        return {
            "loop_id": loop_id,
            "blocks": [{"id": b["id"]} for b in blocks if b.get("id")],
        }
    finally:
        conn.close()


@router.get("/{loop_id}/calibration-set")
async def get_calibration_set(loop_id: str) -> dict:
    """Return the calibration_set_json stored at loop creation. Used by the
    viewer's anchor inspector to map anchor indices → real items. Spec §4.11.
    """
    import json as _json

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT calibration_set_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        raw = row["calibration_set_json"] or "[]"
        items = _json.loads(raw) if raw else []
    finally:
        conn.close()
    return {"loop_id": loop_id, "items": items}


@router.get("/{loop_id}/rubric/versions")
async def get_rubric_versions(loop_id: str) -> dict:
    """Return all rubric versions for a loop, oldest first.

    Each version is immutable; mutations create new rows. The viewer's rubric
    rail uses this to render the version dropdown + diff between adjacent
    versions. Spec §4.11.
    """
    import json as _json

    from ..loop.storage import load_rubric_versions

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT id FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        rows = load_rubric_versions(conn, loop_id=loop_id)
    finally:
        conn.close()

    versions = []
    for r in rows:
        criteria = _json.loads(r.get("criteria_json") or "[]")
        drift_raw = r.get("council_drift_summary_json")
        drift = _json.loads(drift_raw) if drift_raw else None
        versions.append({
            "id": r["id"],
            "parent_version_id": r.get("parent_version_id"),
            "layer_introduced": r["layer_introduced"],
            "criteria": criteria,
            "generated_from": r["generated_from"],
            "council_drift_summary": drift,
            "created_at": r.get("created_at"),
        })
    return {"loop_id": loop_id, "versions": versions}


class RubricEditBody(BaseModel):
    """Body for POST /rubric/edit. The user-edited rubric replaces the
    engine-proposed one; the edit is persisted as a new rubric_version
    (parent=current) and a rubric_decision directive resumes the engine.
    """
    rubric: dict
    rationale: str | None = None


@router.post("/{loop_id}/rubric/edit")
async def edit_radical_rubric(loop_id: str, body: RubricEditBody) -> dict:
    """Approve a radical proposal with user edits.

    Differs from /rubric/approve by persisting a NEW rubric_version with
    `generated_from='user_edit'` before submitting the directive. Spec §4.10.
    """
    import json as _json
    from datetime import UTC, datetime as _dt, timedelta as _td
    from uuid import uuid4

    from ..loop.pause_registry import resume as _resume
    from ..loop.storage import (
        get_current_rubric_version_id,
        insert_rubric_version,
        set_loop_paused,
        set_pending_directive,
    )

    rubric = body.rubric
    criteria = rubric.get("criteria")
    if not isinstance(criteria, list) or len(criteria) == 0:
        raise HTTPException(status_code=400, detail="rubric.criteria must be non-empty list")

    conn = _conn()
    try:
        loop_row = conn.execute(
            "SELECT id FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if loop_row is None:
            raise HTTPException(status_code=404, detail="loop not found")

        parent_id = get_current_rubric_version_id(conn, loop_id=loop_id)
        new_id = str(uuid4())
        insert_rubric_version(
            conn, version_id=new_id, loop_id=loop_id,
            parent_version_id=parent_id, layer_introduced=-1,
            criteria_json=_json.dumps(criteria),
            generated_from="user_edit",
            council_drift_summary_json=None,
        )

        decision_payload = {
            "approved": True,
            "rubric": rubric,
            "rationale": body.rationale or "",
            "edited_version_id": new_id,
        }
        expires = (_dt.now(UTC) + _td(hours=24)).isoformat()
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_decision",
            payload_json=_json.dumps(decision_payload), expires_at=expires,
        )
        _resume(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=False)

        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_resumed",
                  data={"by": "user", "reason": "rubric_edited",
                        "edited_version_id": new_id}),
        )
    finally:
        conn.close()
    return {"ok": True, "approved": True, "new_version_id": new_id}


@router.get("/{loop_id}/events")
async def stream_events(
    loop_id: str,
    since: int = Query(0, ge=0),
    since_seq: int | None = Query(None, ge=0, description="Frontend alias for `since`."),
    replay_only: int = Query(0, description="1 = replay stored + stop; 0 = long-poll (v1)"),
):
    cursor = since_seq if since_seq is not None else since

    async def _stream():
        conn = _conn()
        try:
            events = get_events_since(conn, loop_id=loop_id, since_sequence_id=cursor)
            for e in events:
                yield {
                    "data": json.dumps({
                        "sequence_id": e["sequence_id"],
                        "ts": e["ts"],
                        "kind": e["kind"],
                        "data": e["data"],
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
    bakeoff_id: str | None = Query(None),
) -> dict:
    conn = _conn()
    try:
        conditions: list[str] = []
        if status == "running":
            conditions.append("halt_reason IS NULL")
        elif status == "halted":
            conditions.append("halt_reason IS NOT NULL AND halt_reason != 'plateau'")
        elif status == "plateau":
            conditions.append("halt_reason = 'plateau'")
        if bakeoff_id is not None:
            conditions.append("bakeoff_id = ?")

        where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        params: list[Any] = []
        if bakeoff_id is not None:
            params.append(bakeoff_id)
        params.append(limit)

        loop_rows = conn.execute(
            f"SELECT id, agent_id, mode, started_at, halt_reason, halted_at, "  # noqa: S608
            f"name, agent_spec_json "
            f"FROM loops {where_sql} "
            f"ORDER BY started_at DESC LIMIT ?",
            params,
        ).fetchall()

        out: list[dict] = []
        for lr in loop_rows:
            nodes = conn.execute(
                "SELECT id, score, delta_from_parent, accepted, layer, parent_id "
                "FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
                (lr["id"],),
            ).fetchall()

            if nodes:
                baseline = nodes[0]["score"]
                accepted_nodes = [n for n in nodes if n["accepted"]]
                best = accepted_nodes[-1]["score"] if accepted_nodes else baseline
                delta = best - baseline
                score_by_layer = [n["score"] for n in accepted_nodes]
                layers = accepted_nodes[-1]["layer"] if accepted_nodes else 0
                iters = sum(1 for n in nodes if n["parent_id"] is not None)
            else:
                # Just-created loop — no baseline yet. Show as running with zeros so
                # the viewer + sidebar can find it instead of treating it as 404.
                baseline = 0.0
                best = 0.0
                delta = 0.0
                score_by_layer = []
                layers = 0
                iters = 0

            if lr["halt_reason"] is None:
                status_val = "running"
            elif lr["halt_reason"] == "plateau":
                status_val = "plateau"
            else:
                status_val = "halted"

            # SQLite CURRENT_TIMESTAMP returns "YYYY-MM-DD HH:MM:SS" (UTC, no tz).
            # Convert to ISO 8601 with explicit Z so the frontend doesn't parse
            # it as local time and compute negative "Xs ago" durations.
            started_iso = lr["started_at"]
            if started_iso and "T" not in started_iso:
                started_iso = started_iso.replace(" ", "T") + "Z"

            out.append({
                "id": lr["id"],
                "name": lr["name"],
                "agent_archetype": _archetype_for(lr),
                "status": status_val,
                "baseline_score": baseline,
                "best_score": best,
                "delta": delta,
                "layers": layers,
                "iters": iters,
                "started_at": started_iso,
                "halt_reason": lr["halt_reason"],
                "score_by_layer": score_by_layer,
            })
        return {"loops": out}
    finally:
        conn.close()


@router.get("/{loop_id}")
async def get_loop(loop_id: str) -> dict:
    """Single loop record by id, shaped like a list entry (includes bakeoff_id).

    Used by the frontend useRun() fallback when the URL param is a loop id
    rather than a bakeoff id. Idempotent. 404 if loop not found.
    """
    conn = _conn()
    try:
        lr = conn.execute(
            "SELECT id, agent_id, mode, started_at, halt_reason, halted_at, "
            "name, agent_spec_json, bakeoff_id "
            "FROM loops WHERE id = ?",
            (loop_id,),
        ).fetchone()
        if lr is None:
            raise HTTPException(status_code=404, detail="loop_not_found")

        nodes = conn.execute(
            "SELECT id, score, delta_from_parent, accepted, layer, parent_id "
            "FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
            (loop_id,),
        ).fetchall()

        if nodes:
            baseline = nodes[0]["score"]
            accepted_nodes = [n for n in nodes if n["accepted"]]
            best = accepted_nodes[-1]["score"] if accepted_nodes else baseline
            delta = best - baseline
            score_by_layer = [n["score"] for n in accepted_nodes]
            layers = accepted_nodes[-1]["layer"] if accepted_nodes else 0
            iters = sum(1 for n in nodes if n["parent_id"] is not None)
        else:
            baseline = 0.0
            best = 0.0
            delta = 0.0
            score_by_layer = []
            layers = 0
            iters = 0

        if lr["halt_reason"] is None:
            status_val = "running"
        elif lr["halt_reason"] == "plateau":
            status_val = "plateau"
        else:
            status_val = "halted"

        started_iso = lr["started_at"]
        if started_iso and "T" not in started_iso:
            started_iso = started_iso.replace(" ", "T") + "Z"

        return {
            "id": lr["id"],
            "name": lr["name"],
            "agent_archetype": _archetype_for(lr),
            "status": status_val,
            "baseline_score": baseline,
            "best_score": best,
            "delta": delta,
            "layers": layers,
            "iters": iters,
            "started_at": started_iso,
            "halt_reason": lr["halt_reason"],
            "score_by_layer": score_by_layer,
            "bakeoff_id": lr["bakeoff_id"],
        }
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
            "eval_metadata": json.loads(row["eval_metadata_json"] or "{}"),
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

    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    started = start_in_background(loop_id, db_path)
    return {"started": started, "already_running": not started and is_running(loop_id)}


class DirectiveBody(BaseModel):
    kind: Literal["try_strategy", "halt_branch", "force_target", "retry_node", "custom_strategy"]
    strategy: str | None = None
    target: str | None = None
    nl_instruction: str | None = None
    from_node: str | None = None


@router.post("/{loop_id}/pause")
async def pause_loop(loop_id: str) -> dict:
    """Pause the engine at its next iteration boundary.

    Clears the pause event so the engine's `await get_pause_event(loop_id).wait()`
    blocks until /resume is called. Persists `paused=1` to loops for SSE replay
    durability and emits `loop_paused` event.
    """
    from ..loop.pause_registry import pause as _pause
    from ..loop.storage import set_loop_paused

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        _pause(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=True)
        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_paused", data={"by": "user"}),
        )
    finally:
        conn.close()
    return {"ok": True, "paused": True}


@router.post("/{loop_id}/resume")
async def resume_loop(loop_id: str) -> dict:
    """Resume a paused engine.

    Sets the pause event so the engine's wait() returns. Persists `paused=0` and
    emits `loop_resumed` event. Idempotent — safe to call when not paused.
    """
    from ..loop.pause_registry import resume as _resume
    from ..loop.storage import set_loop_paused

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        _resume(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=False)
        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_resumed", data={"by": "user"}),
        )
    finally:
        conn.close()
    return {"ok": True, "paused": False}


class RubricApproveBody(BaseModel):
    """Optional override — if rubric is omitted, engine uses the proposal stored in
    its emitted rubric_evolution_pending event. Frontend typically echoes the
    proposed_rubric back (possibly with user edits) via this field."""

    rubric: dict | None = None
    rationale: str | None = None


@router.post("/{loop_id}/rubric/approve")
async def approve_radical_rubric(loop_id: str, body: RubricApproveBody) -> dict:
    """Approve a pending radical rubric proposal.

    Writes pending_directive(kind="rubric_decision", payload={approved: True, rubric})
    then resumes the engine. The engine pops the directive on next iteration top
    and swaps cfg.rubric, persists rubric_version, resets plateau counter.

    If body.rubric is omitted, attempts to read the previously-stored
    rubric_proposal directive payload to use the engine-proposed rubric verbatim.
    """
    import json as _json
    from datetime import UTC, datetime as _dt, timedelta as _td

    from ..loop.pause_registry import resume as _resume
    from ..loop.storage import set_loop_paused, set_pending_directive

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")

        rubric = body.rubric
        if rubric is None:
            # Read currently-pending proposal
            pending = conn.execute(
                "SELECT kind, payload_json FROM pending_directives WHERE loop_id=?",
                (loop_id,),
            ).fetchone()
            if pending is None or pending["kind"] != "rubric_proposal":
                raise HTTPException(
                    status_code=400,
                    detail="no pending rubric proposal — pass rubric in body",
                )
            payload = _json.loads(pending["payload_json"])
            rubric = payload.get("proposed_rubric")
            if not isinstance(rubric, dict) or not rubric.get("criteria"):
                raise HTTPException(
                    status_code=400, detail="stored proposal has no rubric",
                )

        decision_payload = {
            "approved": True,
            "rubric": rubric,
            "rationale": body.rationale or "",
        }
        expires = (_dt.now(UTC) + _td(hours=24)).isoformat()
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_decision",
            payload_json=_json.dumps(decision_payload), expires_at=expires,
        )
        _resume(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=False)
        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_resumed",
                  data={"by": "user", "reason": "rubric_approved"}),
        )
    finally:
        conn.close()
    return {"ok": True, "approved": True}


@router.post("/{loop_id}/rubric/reject")
async def reject_radical_rubric(loop_id: str) -> dict:
    """Reject a pending radical rubric proposal.

    Writes pending_directive(kind="rubric_decision", payload={approved: False})
    then resumes. Engine pops it, emits rubric_evolution_rejected. Plateau
    counter stays at threshold → next iter top → budget halts as plateau.
    """
    import json as _json
    from datetime import UTC, datetime as _dt, timedelta as _td

    from ..loop.pause_registry import resume as _resume
    from ..loop.storage import set_loop_paused, set_pending_directive

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")

        decision_payload = {"approved": False, "reason": "user_rejected"}
        expires = (_dt.now(UTC) + _td(hours=24)).isoformat()
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_decision",
            payload_json=_json.dumps(decision_payload), expires_at=expires,
        )
        _resume(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=False)
        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_resumed",
                  data={"by": "user", "reason": "rubric_rejected"}),
        )
    finally:
        conn.close()
    return {"ok": True, "approved": False}


@router.post("/{loop_id}/directive")
async def submit_directive(loop_id: str, d: DirectiveBody) -> dict:
    """Append user_directive event so the live stream + UI reflect it.

    Selector pickup of directives is deferred — this endpoint records the intent.
    """
    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(
                loop_id=loop_id,
                sequence_id=next_seq,
                kind="user_directive",
                data=d.model_dump(exclude_none=True),
            ),
        )
    finally:
        conn.close()
    return {"ok": True}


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


@router.get("/{loop_id}/proposals")
async def list_proposals(loop_id: str, status: str | None = None) -> dict:
    """List discovery-emitted strategy proposals for a loop. Spec §4.10."""
    from ..loop.storage import load_strategy_proposals

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        rows = load_strategy_proposals(conn, loop_id=loop_id, status=status)
    finally:
        conn.close()
    return {
        "loop_id": loop_id,
        "proposals": [
            {
                "proposal_id": r["id"],
                "name": r["name"],
                "description": r["description"],
                "source_urls": r["source_urls"],
                "authority_score": r["authority_score"],
                "estimated_effort": r["estimated_effort"],
                "pseudocode": r["pseudocode"],
                "status": r["status"],
                "created_at": r.get("created_at"),
            }
            for r in rows
        ],
    }


@router.post("/{loop_id}/proposals/{proposal_id}/approve")
async def approve_proposal(loop_id: str, proposal_id: str) -> dict:
    """User-approve a pending discovery proposal. Spec §4.10."""
    from ..loop.storage import (
        load_strategy_proposals, update_strategy_proposal_status,
    )

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        rows = load_strategy_proposals(conn, loop_id=loop_id)
        if not any(r["id"] == proposal_id for r in rows):
            raise HTTPException(status_code=404, detail="proposal not found")
        update_strategy_proposal_status(conn, proposal_id=proposal_id, status="user_approved")
        next_seq = conn.execute(
            "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
            (loop_id,),
        ).fetchone()[0]
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="strategy_proposed",
                  data={"proposal_id": proposal_id, "status": "user_approved", "by": "user"}),
        )
    finally:
        conn.close()
    return {"ok": True, "status": "user_approved"}


@router.post("/{loop_id}/proposals/{proposal_id}/reject")
async def reject_proposal(loop_id: str, proposal_id: str) -> dict:
    """User-reject a pending discovery proposal. Spec §4.10."""
    from ..loop.storage import (
        load_strategy_proposals, update_strategy_proposal_status,
    )

    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        rows = load_strategy_proposals(conn, loop_id=loop_id)
        if not any(r["id"] == proposal_id for r in rows):
            raise HTTPException(status_code=404, detail="proposal not found")
        update_strategy_proposal_status(conn, proposal_id=proposal_id, status="rejected")
        next_seq = conn.execute(
            "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
            (loop_id,),
        ).fetchone()[0]
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="strategy_proposed",
                  data={"proposal_id": proposal_id, "status": "rejected", "by": "user"}),
        )
    finally:
        conn.close()
    return {"ok": True, "status": "rejected"}


def _archetype_for(meta_row: Any) -> str:
    """Resolve archetype for the loops list response.

    For custom loops (agent_spec_json non-null), parse and read the archetype
    field from the spec. For legacy reference loops, fall back to the hardcoded
    id-map.
    """
    # meta_row is sqlite3.Row or dict — both support __getitem__
    spec_json = None
    try:
        spec_json = meta_row["agent_spec_json"]
    except (KeyError, IndexError):
        spec_json = None
    if spec_json:
        try:
            data = json.loads(spec_json)
            archetype = data.get("archetype")
            if archetype:
                return archetype
        except (ValueError, TypeError):
            pass
    return {
        "humor": "solo",
        "coder": "multi-agent",
        "rag": "tool-heavy",
    }.get(meta_row["agent_id"], "solo")
