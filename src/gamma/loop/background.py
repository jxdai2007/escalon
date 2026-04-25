"""Detached background loop runner. Spec §5.2 (simple asyncio variant for v0).

Uses mock eval/diagnose/pick/apply functions so the demo runs without real LLM keys.
Real wiring (via gamma.loop.integrations) swaps in at Layer 7 hardening.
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

    spec = AgentSpec(
        agent_id=row["agent_id"],
        archetype="solo",
        task_description="demo",
        blocks=[Block(id="b0", name="main", prompt="placeholder", model="haiku")],
    )

    async def fake_eval(spec_in: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        score = min(0.45 + 0.04 * len(spec_in.blocks[0].prompt), 0.9)
        return [
            Trace(agent_id=spec_in.agent_id, input=r, final_output="x", score=score)
            for r in batch
        ], score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="demo")

    async def fake_pick(**kwargs: Any) -> StrategyPick:
        return StrategyPick(
            strategy="prompt-rewrite", target="b0",
            expected_gain=0.05, rationale="demo iteration",
        )

    async def fake_apply(
        agent: AgentVersion,
        pick: StrategyPick,
        failure_examples: list[Trace],
        rubric: Any,
    ) -> AgentVersion:
        new_spec = agent.spec.with_block(
            "b0", prompt=agent.spec.blocks[0].prompt + "+",
        )
        return AgentVersion(
            id=f"{agent.id}+",
            spec=new_spec, score=0.0, layer=0,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id=f"{loop_id}-root", spec=spec, score=0.0, layer=0),
        eval_batch=[{"input": f"demo-{i}"} for i in range(5)],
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

    Selects pipeline based on GAMMA_USE_MOCK_PIPELINE env var.
    """
    import os
    if is_running(loop_id):
        return False

    use_mock = os.environ.get("GAMMA_USE_MOCK_PIPELINE", "0") == "1"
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

    from ..api.reference_agents import REFERENCE_AGENTS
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

        ref = next((r for r in REFERENCE_AGENTS if r["agent_id"] == agent_id), None)
        task_description = ref["task_description"] if ref else f"Demo task for {agent_id}"
        eval_batch = list(ref["default_eval_batch"]) if ref else [{"input": "demo"}]

        spec = _build_default_spec_for(agent_id, task_description)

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
