"""Adapters from escalon.eval + escalon.introspect to the loop engine's pluggable fns.

Each `make_*` builder returns an async callable with the engine's expected signature,
closing over the real dependencies. This is the seam between Layer 2 (loop) and Layer 1.

Signature conventions (from engine.py call sites):
- eval_fn(spec, batch) -> (traces, mean_score)
- diagnose_fn(agent, traces) -> Diagnosis
- meta_select_fn(arch=, diagnosis=, rubric=, library=, local_history=, ...) -> StrategyPick | None
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..agents.base import AgentSpec, Trace
from ..api.models import Diagnosis, StrategyPick
from ..orchestrator.runner import _run_agent_batch
from .config import AgentVersion


def make_eval_fn(
    *,
    score_fn: Callable[[Trace], Awaitable[float]],
    concurrency: int = 5,
) -> Callable[[AgentSpec, list[dict]], Awaitable[tuple[list[Trace], float]]]:
    """Wrap _run_agent_batch with a fixed score_fn and concurrency.

    Returns an EvalFn with signature (spec, batch) -> (traces, mean_score).
    """

    async def eval_fn(
        spec: AgentSpec,
        batch: list[dict],
    ) -> tuple[list[Trace], float]:
        traces, scores = await _run_agent_batch(spec, batch, score_fn, concurrency=concurrency)
        mean = sum(scores) / len(scores) if scores else 0.0
        return traces, mean

    return eval_fn


def make_diagnose_fn(
    *,
    task_description: str,
    rubric_criteria: list[str],
    epsilon: float = 0.5,
    num_blocks: int = 1,
    fail_threshold: float | None = None,
) -> Callable[[AgentVersion, list[Trace]], Awaitable[Diagnosis]]:
    """Adapt escalon.eval.diagnose.run_diagnosis to the engine's DiagnoseFn contract.

    Closure captures the args run_diagnosis requires that the engine does not supply
    per-call: task_description, rubric_criteria, epsilon, num_blocks.

    Trace fields are mapped to the dict shape run_diagnosis expects:
      trajectory_steps  <- [step.output for step in trace.steps]
      final_output      <- trace.final_output

    The returned DiagnosisResult (dataclass) is converted to Diagnosis (BaseModel)
    by projecting failure_modes, block_blame, and root_cause.

    fail_threshold: score threshold below which a trace is considered failed.
      Defaults to epsilon when None.
    """
    from ..eval.diagnose import run_diagnosis

    _fail_threshold = fail_threshold if fail_threshold is not None else epsilon

    def _trace_to_dict(trace: Trace) -> dict:
        return {
            "trajectory_steps": [step.output for step in trace.steps],
            "final_output": trace.final_output,
        }

    async def diagnose_fn(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        all_dicts = [_trace_to_dict(t) for t in traces]

        # Identify failed traces by score (or passed flag if score unavailable).
        failed_dicts: list[dict] = []
        for t in traces:
            if t.score is not None:
                if t.score < _fail_threshold:
                    failed_dicts.append(_trace_to_dict(t))
            elif t.passed is not None:
                if not t.passed:
                    failed_dicts.append(_trace_to_dict(t))
            else:
                # No signal — treat as failed so diagnosis has material to work with.
                failed_dicts.append(_trace_to_dict(t))

        result = await run_diagnosis(
            task_description=task_description,
            rubric_criteria=rubric_criteria,
            traces=all_dicts,
            failed_traces=failed_dicts,
            epsilon=epsilon,
            num_blocks=num_blocks,
        )

        return Diagnosis(
            failure_modes=result.failure_modes,
            block_blame=result.block_blame,
            root_cause=result.root_cause,
        )

    return diagnose_fn


def make_meta_select_fn(
    *,
    task_properties: set[str] | None = None,
    max_picks: int = 3,
) -> Callable[..., Awaitable[StrategyPick | None]]:
    """Adapt escalon.introspect.selector.select_strategies to the engine's MetaSelectFn.

    Engine calls: meta_select_fn(arch=, diagnosis=, rubric=, library=, local_history=, ...)
    select_strategies takes: (arch, diagnosis, rubric, task_properties, *, client, max_picks)

    'library' and 'local_history' from the engine are accepted but not forwarded —
    select_strategies maintains its own catalog. task_properties comes from the closure
    but can be overridden via kwargs.

    Returns the top pick (picks[0]) or None if the selector yields an empty list.
    """
    from ..introspect.selector import select_strategies

    _task_properties: set[str] = task_properties if task_properties is not None else set()

    async def meta_select_fn(**kwargs: object) -> StrategyPick | None:
        arch = kwargs.get("arch")
        diagnosis = kwargs.get("diagnosis")
        rubric = kwargs.get("rubric")
        # Allow caller to override task_properties per-call.
        tp: set[str] = kwargs.get("task_properties", _task_properties)  # type: ignore[assignment]

        if arch is None or diagnosis is None or rubric is None:
            return None

        response = await select_strategies(
            arch,  # type: ignore[arg-type]
            diagnosis,  # type: ignore[arg-type]
            rubric,  # type: ignore[arg-type]
            tp,
            max_picks=max_picks,
        )

        return response.picks[0] if response.picks else None

    return meta_select_fn
