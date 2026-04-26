"""Detached background loop runner. Spec §5.2 (simple asyncio variant for v0).

Uses mock eval/diagnose/pick/apply functions so the demo runs without real LLM keys.
Real wiring (via escalon.loop.integrations) swaps in at Layer 7 hardening.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Any

from ..agents.base import AgentSpec, Block, Trace
from ..api.models import Diagnosis, StrategyPick
from .config import AgentVersion, Budget, LoopConfig
from .engine import run_loop
from .storage import init_schema

_RUNNING_TASKS: dict[str, asyncio.Task] = {}


async def _resolve_spec_for_pipeline(conn, loop_id: str):
    """Read AgentSpec + eval_batch from the loops row.

    For custom loops (agent_id="solo_generic") with no persisted spec, run
    spec inference inline using task_description + style/bad/values, build
    the spec, persist it back to the loops row, then continue.

    Returns (spec, eval_batch, task_description, custom_meta).
    Raises ValueError only for unknown legacy agent_ids without spec.
    """
    import json as _json
    from .storage import load_loop_meta

    meta = load_loop_meta(conn, loop_id=loop_id)
    if meta is None:
        raise ValueError(f"loop_id {loop_id!r} not found")

    custom_meta = {
        "style_examples": _json.loads(meta["style_examples_json"]) if meta.get("style_examples_json") else [],
        "bad_examples":   _json.loads(meta["bad_examples_json"])   if meta.get("bad_examples_json")   else [],
        "values_text":    meta.get("values_text") or "",
        "calibration_set": _json.loads(meta["calibration_set_json"]) if meta.get("calibration_set_json") else [],
    }

    if meta.get("agent_spec_json"):
        from ..agents.generic_solo import spec_from_dict
        spec = spec_from_dict(_json.loads(meta["agent_spec_json"]))
        eval_batch = (
            _json.loads(meta["eval_batch_json"])
            if meta.get("eval_batch_json")
            else [{"input": "demo"}]
        )
        task_description = meta.get("task_description") or spec.task_description
        # Ensure the runner is registered (importing the module is idempotent;
        # the @register_runner decorator runs at import time).
        if spec.agent_id == "solo_generic":
            from ..agents import generic_solo  # noqa: F401
        return spec, eval_batch, task_description, custom_meta

    if meta["agent_id"] == "solo_generic":
        # Inline inference fallback: description + style/bad/values → spec
        from ..intake.spec_inference import infer_spec_and_rubric
        from ..agents.generic_solo import build_generic_solo_spec, spec_to_dict
        from ..agents import generic_solo  # noqa: F401  — register runner

        task_description = meta.get("task_description") or "an assistant task"
        eval_batch = (
            _json.loads(meta["eval_batch_json"])
            if meta.get("eval_batch_json")
            else [{"input": "demo"}]
        )

        payload = await infer_spec_and_rubric(
            description=task_description,
            values_text=custom_meta["values_text"] or None,
            good_examples=custom_meta["style_examples"] or None,
            bad_examples=custom_meta["bad_examples"] or None,
        )
        s = payload.spec
        spec = build_generic_solo_spec(
            task_description=s.get("task_description") or task_description,
            block_prompt=s["block_prompt"],
            model=s.get("model"),
            style_examples=custom_meta["style_examples"] or None,
            max_tokens=int(s.get("max_tokens", 256)),
            temperature=float(s.get("temperature", 0.7)),
        )
        # Persist inferred spec back to the loops row
        conn.execute(
            "UPDATE loops SET agent_spec_json=? WHERE id=?",
            (_json.dumps(spec_to_dict(spec)), loop_id),
        )
        return spec, eval_batch, spec.task_description, custom_meta

    # Legacy reference-agent fallback
    from ..api.reference_agents import REFERENCE_AGENTS
    agent_id = meta["agent_id"]
    ref = next((r for r in REFERENCE_AGENTS if r["agent_id"] == agent_id), None)
    if ref is None:
        raise ValueError(
            f"loop {loop_id} has no agent_spec_json and agent_id {agent_id!r} "
            f"is not a known reference agent"
        )
    task_description = ref["task_description"]
    eval_batch = list(ref["default_eval_batch"])
    spec = _build_default_spec_for(agent_id, task_description)
    return spec, eval_batch, task_description, custom_meta


def is_running(loop_id: str) -> bool:
    task = _RUNNING_TASKS.get(loop_id)
    return task is not None and not task.done()


def halt_loop(loop_id: str) -> bool:
    """Cancel background task if running. Return True if a task was cancelled."""
    task = _RUNNING_TASKS.get(loop_id)
    if task is None or task.done():
        return False
    task.cancel()
    _RUNNING_TASKS.pop(loop_id, None)
    return True


async def _run_mock_pipeline(loop_id: str, db_path: str) -> None:
    """Mock pipeline — produces realistic lineage tree without real LLM calls."""
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    row = conn.execute(
        "SELECT agent_id, mode, budget_json FROM loops WHERE id=?", (loop_id,)
    ).fetchone()
    if row is None:
        conn.close()
        return

    budget = Budget(**json.loads(row["budget_json"]))

    try:
        spec, eval_batch, task_description, _ = await _resolve_spec_for_pipeline(conn, loop_id)
    except ValueError as e:
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "mock pipeline: cannot resolve spec for loop_id=%s — %s", loop_id, e,
        )
        conn.close()
        return

    async def fake_eval(spec_in: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        score = min(0.45 + 0.04 * len(spec_in.blocks[0].prompt), 0.9)
        return [
            Trace(agent_id=spec_in.agent_id, input=r, final_output="x", score=score)
            for r in batch
        ], score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="demo")

    async def fake_pick(**kwargs: Any) -> StrategyPick:
        target_block = spec.blocks[0].id if spec.blocks else "block0"
        return StrategyPick(
            strategy="prompt-rewrite", target=target_block,
            expected_gain=0.05, rationale="demo iteration",
        )

    async def fake_apply(
        agent: AgentVersion,
        pick: StrategyPick,
        failure_examples: list[Trace],
        rubric: Any,
    ) -> AgentVersion:
        target = pick.target or agent.spec.blocks[0].id
        new_spec = agent.spec.with_block(
            target, prompt=agent.spec.blocks[0].prompt + "+",
        )
        return AgentVersion(
            id=f"{agent.id}+",
            spec=new_spec, score=0.0, layer=0,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id=f"{loop_id}-root", spec=spec, score=0.0, layer=0),
        eval_batch=eval_batch,
        rubric={"criteria": [{"name": "demo", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode=row["mode"],
        budget=budget,
    )
    try:
        await run_loop(
            cfg,
            eval_fn=fake_eval, diagnose_fn=fake_diagnose,
            meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
            conn=conn,
            loop_id=loop_id,
        )
    except BaseException as _e:  # catch BaseException so CancelledError surfaces a halt reason
        import logging as _logging
        _logging.getLogger(__name__).error(
            "mock pipeline crashed for loop_id=%s: %s", loop_id, _e,
        )
        try:
            from .storage import set_loop_halted
            set_loop_halted(conn, loop_id=loop_id,
                            halt_reason=f"engine_crash: {type(_e).__name__}: {_e}"[:500])
        except Exception:  # noqa: BLE001
            pass
        if isinstance(_e, asyncio.CancelledError):
            raise
    finally:
        conn.close()
        _RUNNING_TASKS.pop(loop_id, None)


def _build_default_spec_for(agent_id: str, task_description: str):  # noqa: ARG001
    """Build a default AgentSpec for the given agent_id using per-agent build_spec()."""
    if agent_id == "humor":
        from ..agents.humor_captioner import build_spec
        return build_spec()
    if agent_id == "coder":
        from ..agents.multi_agent_coder import build_spec
        return build_spec()
    if agent_id == "rag":
        from ..agents.react_rag import build_spec
        return build_spec()
    raise ValueError(f"unknown agent_id {agent_id!r}")


def start_in_background(loop_id: str, db_path: str) -> bool:
    """Return True if started; False if already running.

    Selects pipeline based on ESCALON_USE_MOCK_PIPELINE env var.
    """
    import os
    if is_running(loop_id):
        return False

    use_mock = os.environ.get("ESCALON_USE_MOCK_PIPELINE", "0") == "1"
    pipeline_fn = _run_mock_pipeline if use_mock else _run_real_pipeline
    task = asyncio.create_task(pipeline_fn(loop_id, db_path))
    _RUNNING_TASKS[loop_id] = task
    return True


async def _run_real_pipeline(loop_id: str, db_path: str) -> None:
    """Real LLM pipeline. Layer 7 §5.

    Falls back to mock if OPENROUTER_API_KEY missing. Falls back silently
    for any unhandled exception to keep demo resilient.
    """
    import logging
    import os

    logger = logging.getLogger(__name__)

    if not os.environ.get("OPENROUTER_API_KEY"):
        logger.warning("OPENROUTER_API_KEY missing — falling back to mock pipeline")
        await _run_mock_pipeline(loop_id, db_path)
        return

    from .config import AgentVersion, Budget, LoopConfig
    from .cost_meter import CostMeter
    from .engine import run_loop
    from .real_pipeline import build_real_pipeline
    from .storage import init_schema

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    try:
        row = conn.execute(
            "SELECT agent_id, mode, budget_json FROM loops WHERE id=?",
            (loop_id,),
        ).fetchone()
        if row is None:
            logger.warning("real_pipeline: loop_id=%s not found", loop_id)
            return

        budget = Budget(**json.loads(row["budget_json"]))
        agent_id = row["agent_id"]

        spec, eval_batch, task_description, _custom_meta = await _resolve_spec_for_pipeline(conn, loop_id)

        # Build arch_profile from spec so meta-selector has archetype context
        _archetype_map = {
            "solo": "solo", "multi-agent": "multi-agent",
            "tool-heavy": "tool-heavy", "rag-heavy": "rag-heavy", "hybrid": "hybrid",
        }
        _arch_profile = {
            "archetype": _archetype_map.get(spec.archetype, "solo"),
            "num_blocks": len(spec.blocks),
            "num_tools": len(spec.tools),
            "uses_retrieval": spec.archetype in ("rag-heavy", "tool-heavy"),
        }

        cost_meter = CostMeter()
        pipeline = build_real_pipeline(
            agent_id=agent_id, rubric_obj=None, cost_meter=cost_meter,
            custom_meta=_custom_meta,
        )

        cfg = LoopConfig(
            agent=AgentVersion(id=f"{loop_id}-root", spec=spec, score=0.0, layer=0,
                               arch_profile=_arch_profile),
            eval_batch=eval_batch,
            rubric={},
            strategy_library=["prompt-rewrite", "critic-insert", "self-consistency",
                              "self-refine", "context-compress"],
            mode=row["mode"],
            budget=budget,
        )

        await run_loop(
            cfg,
            eval_fn=pipeline["eval_fn"],
            diagnose_fn=pipeline["diagnose_fn"],
            meta_select_fn=pipeline["meta_select_fn"],
            apply_strategy_fn=pipeline["apply_strategy_fn"],
            conn=conn,
            cost_meter=cost_meter,
            loop_id=loop_id,
        )
    except Exception as e:  # noqa: BLE001
        logger.exception("real pipeline failed for loop_id=%s: %s", loop_id, e)
    finally:
        conn.close()
        _RUNNING_TASKS.pop(loop_id, None)
