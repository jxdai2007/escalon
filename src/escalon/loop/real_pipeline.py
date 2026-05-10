"""Real LLM pipeline assembler. Layer 7 spec §5.

Wraps the real eval stack into the 4 pluggable fns run_loop needs.

IMPORTANT LIMITATION (v0): SBCClassifier, JudgeFlowBlame, and the reference agent
runners each instantiate their own LLMClient internally. The CostMeter passed
into build_real_pipeline only tracks cost from THIS module's direct calls
(rubric generation, rubric eval, meta-selector). Diagnosis and agent-run costs
are not tracked via the shared meter. Total cost surfacing (live $ counter,
absolute cap) may under-report. Fix requires refactoring those modules to
accept a shared client — out of scope for Layer 7 v0.

Signature adaptations vs. task description:
- RubricEvaluator.evaluate_trajectory(task_description, rubric, steps) — takes
  task_description + rubric + list[str] steps, NOT (trace, rubric). We extract
  steps from trace.steps and task_description from spec.task_description.
- run_diagnosis is keyword-only and accepts (task_description, rubric_criteria,
  traces, failed_traces, epsilon, num_blocks) — no client param, returns
  DiagnosisResult not api.models.Diagnosis. We bridge to api.models.Diagnosis.
- select_strategies client param is keyword-only.
- DiagnoseFn engine signature expects api.models.Diagnosis; DiagnosisResult is
  a dataclass superset — we project it down.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import os as _os
from typing import Any

from ..agents.base import AgentSpec, Trace, get_runner
from ..api.models import ArchProfile, AtomicMove, ComposedPick, Diagnosis, Rubric, RubricCriterion, StrategyPick
from .config import AgentVersion
from .cost_meter import CostMeter
from .strategy_adapter import apply_strategy
from ..eval.factory import build_evaluator
from ..eval.rubric import RubricEvaluator, generate_rubric_from_task

_EVAL_EPSILON = 0.5  # score below this counts as a failure for JudgeFlow


def _resolve_pipeline_models(cfg) -> dict[str, str]:
    """Extract model identifiers from LoopConfig.models for executor/judge/mutator roles."""
    return {
        "executor": cfg.models.executor,
        "judge": cfg.models.judge,
        "mutator": cfg.models.mutator,
    }


def build_real_pipeline(
    agent_id: str,
    rubric_obj: Any,
    cost_meter: CostMeter,
    cfg: Any = None,
    custom_meta: dict | None = None,
) -> dict:
    """Build 4 pluggable fns for run_loop wired to real eval stack."""
    from ..eval.client import LLMClient

    # Resolve pipeline model identifiers from config (T4 will wire these into each component).
    _pipeline_models = _resolve_pipeline_models(cfg) if cfg is not None else None

    evaluator_spec = getattr(cfg, "evaluator", None) if cfg is not None else None
    evaluator = build_evaluator(
        evaluator_spec,
        models=_pipeline_models if _pipeline_models is not None else {"executor": "", "judge": "", "mutator": ""},
    )

    client = LLMClient(cost_meter=cost_meter)
    _rubric_cache: dict[str, Any] = {}

    _concurrency = int(_os.environ.get("ESCALON_LLM_CONCURRENCY", "8"))
    # Semaphore is created per pipeline instance so concurrent pipelines don't share limits.
    _semaphore = asyncio.Semaphore(_concurrency)

    async def _get_rubric(task_description: str) -> Any:
        if task_description in _rubric_cache:
            return _rubric_cache[task_description]
        r = await generate_rubric_from_task(task_description, client=client)
        _rubric_cache[task_description] = r
        return r

    async def real_eval_fn(spec: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        runner = get_runner(spec.agent_id)
        cal = (custom_meta or {}).get("calibration_set") or []

        async def _run_one(row: dict) -> Trace:
            async with _semaphore:
                try:
                    trace = await runner(spec, row)
                except Exception as e:  # noqa: BLE001
                    trace = Trace(
                        agent_id=spec.agent_id, input=row, final_output="",
                        meta={"error": f"{type(e).__name__}: {e}"},
                    )
            if cal:
                trace.meta["calibration_set"] = cal
            return trace

        traces = list(await asyncio.gather(*(_run_one(r) for r in batch)))

        # Score path picks based on agent: coder/rag agents already run their
        # ground-truth check (HumanEval test execution / RAG exact-match) inside
        # the runner — `trace.passed` is authoritative. Use it directly so the
        # eval signal matches what users care about (pass@1 for code) instead of
        # an LLM-rubric proxy. Humor + custom agents fall through to rubric.
        agent_id = getattr(spec, "agent_id", "")
        use_ground_truth = agent_id in {"coder", "rag"}

        if use_ground_truth:
            async def _score_one(trace: Trace) -> float:
                if trace.meta.get("error"):
                    trace.score = 0.0
                    return 0.0
                if trace.passed is True:
                    score = 1.0
                elif trace.passed is False:
                    score = 0.0
                else:
                    score = 0.5 if trace.final_output.strip() else 0.0
                trace.score = score
                return score
        else:
            rubric = await _get_rubric(spec.task_description)
            evaluator = RubricEvaluator(client=client)

            async def _score_one(trace: Trace) -> float:
                if trace.meta.get("error"):
                    trace.score = 0.0
                    return 0.0
                async with _semaphore:
                    try:
                        step_texts = [
                            f"{s.block_name}: {s.output}" for s in trace.steps
                        ] or [trace.final_output]
                        result = await evaluator.evaluate_trajectory(
                            spec.task_description, rubric, step_texts
                        )
                        score = float(result.total) / 5.0
                    except Exception as e:  # noqa: BLE001
                        trace.meta["eval_error"] = f"{type(e).__name__}: {e}"
                        score = 0.0
                trace.score = score
                return score

        scores = list(await asyncio.gather(*(_score_one(t) for t in traces)))

        # Agent-broken signal: if >30% errored, signal engine to halt
        error_rate = sum(1 for t in traces if t.meta.get("error")) / max(len(traces), 1)
        if error_rate > 0.3:
            for t in traces:
                t.meta["agent_broken_signal"] = True

        mean = sum(scores) / len(scores) if scores else 0.0
        return traces, mean

    async def real_diagnose_fn(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        import logging
        try:
            from ..eval.diagnose import run_diagnosis

            rubric = _rubric_cache.get(agent.spec.task_description)
            rubric_criteria: list[str] = []
            if rubric is not None:
                rubric_criteria = [
                    f"{c.name}: {c.description}" for c in getattr(rubric, "criteria", [])
                ]

            # Serialize traces for run_diagnosis (expects list[dict])
            def _trace_to_dict(t: Trace) -> dict[str, Any]:
                return {
                    "task_description": agent.spec.task_description,
                    "rubric_criteria": rubric_criteria,
                    "blocks": [
                        {
                            "block_id": s.block_id,
                            "name": s.block_name,
                            "input_summary": s.input_summary,
                            "output_summary": s.output[:200],
                        }
                        for s in t.steps
                    ],
                    "final_output": t.final_output,
                    "score": t.score or 0.0,
                    "trajectory_steps": [
                        f"{s.block_name}: {s.output}" for s in t.steps
                    ],
                }

            traces_dicts = [_trace_to_dict(t) for t in traces]
            failed_dicts = [
                d for d, t in zip(traces_dicts, traces)
                if (t.score or 0.0) < _EVAL_EPSILON or t.meta.get("error")
            ]

            result = await run_diagnosis(
                task_description=agent.spec.task_description,
                rubric_criteria=rubric_criteria,
                traces=traces_dicts,
                failed_traces=failed_dicts,
                epsilon=_EVAL_EPSILON,
                num_blocks=len(agent.spec.blocks),
            )
            # Project DiagnosisResult -> api.models.Diagnosis
            return Diagnosis(
                failure_modes=result.failure_modes,
                block_blame=result.block_blame,
                root_cause=result.root_cause,
            )
        except Exception as e:  # noqa: BLE001
            logging.warning("diagnose failed: %s", e)
            return Diagnosis(
                failure_modes=[],
                block_blame=[],
                root_cause=f"diagnose_unavailable: {e}",
            )

    async def real_meta_select_fn(**kwargs: Any) -> Any:
        """Agentic selector — LLM tool-calling loop per iter (Spec §Q1-Q9)."""
        import logging
        try:
            from ..introspect.agentic_selector import agentic_select_strategies
            from ..loop.storage import upsert_loop_iteration

            # Build valid_block_ids from arch.num_blocks + "whole_agent"/"solo_block"
            arch = kwargs.get("arch")
            num_blocks = getattr(arch, "num_blocks", 1) if arch else 1
            valid_block_ids: set[str] = {f"block_{i}" for i in range(num_blocks)}
            valid_block_ids.add("whole_agent")
            valid_block_ids.add("solo_block")

            # Build diagnosis summary text
            diagnosis = kwargs.get("diagnosis")
            diag_summary = "no diagnosis available"
            if diagnosis is not None:
                parts = [f"root_cause: {getattr(diagnosis, 'root_cause', '?')}"]
                if getattr(diagnosis, "council_disagreement", None):
                    parts.append(f"council: {diagnosis.council_disagreement.summary}")
                if getattr(diagnosis, "block_blame", None):
                    blamed = [b.block_id for b in diagnosis.block_blame[:3]]
                    parts.append(f"top_blame: {blamed}")
                diag_summary = "\n".join(parts)

            # Engine passes loop_id, iter_n, conn, emit via kwargs (added to call site)
            loop_id: str = kwargs.get("loop_id") or "unknown"
            iter_n: int = kwargs.get("iter_n", 0)
            conn: sqlite3.Connection | None = kwargs.get("conn")
            _emit_raw = kwargs.get("emit")
            emit_fn = _emit_raw if callable(_emit_raw) else (lambda k, d: None)

            result = await agentic_select_strategies(
                loop_id=loop_id,
                iter_n=iter_n,
                conn=conn,
                valid_block_ids=valid_block_ids,
                diagnosis_summary=diag_summary,
                emit=emit_fn,
                client=client,
            )

            # Persist telemetry via storage helper (best-effort)
            if conn is not None:
                try:
                    upsert_loop_iteration(
                        conn,
                        loop_id=loop_id,
                        iter_n=iter_n,
                        iter_research_trace_json=json.dumps(result.research_trace),
                        selector_steps_used=result.steps_used,
                        selector_tools_called_json=json.dumps(result.tools_called),
                    )
                    conn.commit()
                except Exception as tel_err:  # noqa: BLE001
                    logging.debug("telemetry persist skipped: %s", tel_err)

            # Convert result.picks (list of dicts) → list[StrategyPick | ComposedPick]
            # Atomic picks become StrategyPick; composed picks become ComposedPick
            # so apply_composed can execute the full plan.
            engine_picks: list[StrategyPick | ComposedPick] = []
            for p in result.picks:
                kind = p.get("kind", "atomic")
                if kind == "atomic":
                    engine_picks.append(StrategyPick(
                        strategy=p["strategy"], target=p["target"],
                        rationale=p.get("rationale", ""),
                        expected_gain=float(p.get("expected_gain", 0.0)),
                        expected_cost=0,
                    ))
                elif kind == "composed":
                    moves = [
                        AtomicMove(
                            strategy=m["strategy"], target=m["target"],
                            hyperparams=m.get("hyperparams", {}) or {},
                        )
                        for m in p.get("plan", [])
                    ]
                    engine_picks.append(ComposedPick(
                        plan=moves,
                        composition_rationale=p.get("rationale", p.get("name", "composed")),
                        expected_gain=float(p.get("expected_gain", 0.0)),
                    ))

            if not engine_picks:
                logging.warning(
                    "agentic selector returned no picks (loop=%s iter=%d)", loop_id, iter_n
                )
                return None

            return engine_picks
        except Exception as e:  # noqa: BLE001
            import logging as _log
            _log.warning("agentic meta-select failed: %s", e)
            return None

    async def real_apply_strategy_fn(
        agent: AgentVersion,
        pick,  # StrategyPick | ComposedPick — engine passes both
        failure_examples: list[Trace],
        rubric: Any,
    ) -> AgentVersion:
        from .strategy_adapter import apply_composed as _apply_composed

        if isinstance(pick, ComposedPick):
            return await _apply_composed(
                agent=agent, pick=pick,
                failure_examples=failure_examples, rubric=rubric,
            )
        return await apply_strategy(
            agent=agent, pick=pick,
            failure_examples=failure_examples, rubric=rubric,
        )

    return {
        "eval_fn": real_eval_fn,
        "diagnose_fn": real_diagnose_fn,
        "meta_select_fn": real_meta_select_fn,
        "apply_strategy_fn": real_apply_strategy_fn,
        "evaluator": evaluator,
    }


def _infer_task_properties(kwargs: dict) -> set[str]:
    """Heuristic tags for FORBIDDEN rule matching. Spec Appendix F."""
    task = ""
    arch = kwargs.get("arch")
    if arch is not None:
        task = getattr(arch, "task_description", "")
        if not task and isinstance(arch, dict):
            task = arch.get("task_description", "")
    task_lower = task.lower()
    props: set[str] = set()
    if any(k in task_lower for k in ["code", "humaneval", "python", "function"]):
        props.add("pure_verification")
    if "hotpot" in task_lower or "multi-hop" in task_lower:
        props.add("multi_hop_reasoning")
    if any(k in task_lower for k in ["caption", "funny", "humor", "creative"]):
        props.add("no_verifiable_signal")
    num_blocks = 0
    if arch is not None:
        num_blocks = getattr(arch, "num_blocks", 0)
        if not num_blocks and isinstance(arch, dict):
            num_blocks = arch.get("num_blocks", 0)
    if num_blocks == 1:
        props.add("single_block_agent")
    return props
