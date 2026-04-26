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
import os as _os
from typing import Any

from ..agents.base import AgentSpec, Trace, get_runner
from ..api.models import ArchProfile, Diagnosis, Rubric, RubricCriterion, StrategyPick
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

        rubric = await _get_rubric(spec.task_description)
        evaluator = RubricEvaluator(client=client)

        async def _score_one(trace: Trace) -> float:
            if trace.meta.get("error"):
                trace.score = 0.0
                return 0.0
            async with _semaphore:
                try:
                    # evaluate_trajectory(task_description, rubric, steps: list[str])
                    step_texts = [
                        f"{s.block_name}: {s.output}" for s in trace.steps
                    ] or [trace.final_output]
                    result = await evaluator.evaluate_trajectory(
                        spec.task_description, rubric, step_texts
                    )
                    # result is TrajectoryEval; normalize total (1..5) to [0,1]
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

    async def real_meta_select_fn(**kwargs: Any) -> StrategyPick | None:
        import logging
        try:
            from ..introspect.selector import select_strategies

            # Coerce arch: dict|None → ArchProfile
            raw_arch = kwargs.get("arch")
            if isinstance(raw_arch, ArchProfile):
                arch_obj = raw_arch
            elif isinstance(raw_arch, dict):
                arch_obj = ArchProfile(**raw_arch)
            else:
                # Build minimal default from cached rubric / spec context
                num_blocks = 1
                if raw_arch is None:
                    # Infer from any cached spec info
                    pass
                arch_obj = ArchProfile(archetype="solo", num_blocks=num_blocks)

            # Coerce rubric: dict|None → Rubric
            raw_rubric = kwargs.get("rubric")
            if isinstance(raw_rubric, Rubric):
                rubric_obj = raw_rubric
            elif isinstance(raw_rubric, dict) and raw_rubric.get("criteria"):
                rubric_obj = Rubric(
                    criteria=[
                        RubricCriterion(**c) if isinstance(c, dict) else c
                        for c in raw_rubric["criteria"]
                    ]
                )
            else:
                # Fall back to a cached rubric if available
                cached = next(iter(_rubric_cache.values()), None)
                if cached is not None and isinstance(cached, Rubric):
                    rubric_obj = cached
                elif cached is not None and hasattr(cached, "criteria"):
                    rubric_obj = cached
                else:
                    rubric_obj = Rubric(criteria=[
                        RubricCriterion(name="quality", description="Overall quality", weight=1.0)
                    ])

            response = await select_strategies(
                arch_obj,
                kwargs.get("diagnosis"),
                rubric_obj,
                _infer_task_properties(kwargs),
                client=client,
                max_picks=1,
            )
            picks = getattr(response, "picks", None) or []
            return picks[0] if picks else None
        except Exception as e:  # noqa: BLE001
            logging.warning("meta-select failed: %s", e)
            return None

    async def real_apply_strategy_fn(
        agent: AgentVersion,
        pick: StrategyPick,
        failure_examples: list[Trace],
        rubric: Any,
    ) -> AgentVersion:
        return await apply_strategy(
            agent=agent,
            pick=pick,
            failure_examples=failure_examples,
            rubric=rubric,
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
