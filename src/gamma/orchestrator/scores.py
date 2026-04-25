"""Score functions for orchestrator variant comparison.

A `ScoreFn = Callable[[Trace], Awaitable[float]]`. Values in [0, 1] where 1 = best.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..agents.base import Trace
from ..api.models import Rubric
from ..eval.rubric import RubricEvaluator

ScoreFn = Callable[[Trace], Awaitable[float]]


async def score_ground_truth(trace: Trace) -> float:
    """Trace.passed → 1.0 / 0.0. Used for coder (pass@1) and rag (exact_match)."""
    if trace.passed is True:
        return 1.0
    if trace.passed is False:
        return 0.0
    # passed is None (no ground-truth check) — best-effort heuristic: non-empty output = 0.5
    return 0.5 if trace.final_output.strip() else 0.0


def score_via_rubric(rubric: Rubric, evaluator: RubricEvaluator | None = None) -> ScoreFn:
    """Factory — returns a ScoreFn that runs RubricEvaluator on each trace's steps.

    The rubric scale is 1..5; we normalize to 0..1 (subtract 1, divide by 4).
    """
    ev = evaluator or RubricEvaluator()

    async def _score(trace: Trace) -> float:
        if not trace.steps:
            return 0.0
        # Join each step's output as one textual step — rubric evaluates holistically.
        steps_text = [s.output for s in trace.steps if s.output]
        if not steps_text:
            return 0.0
        try:
            res = await ev.evaluate_trajectory(trace.meta.get("task_description", ""),
                                                rubric, steps_text)
        except Exception:
            return 0.0
        # Normalize: rubric total ~ 1..5 → 0..1
        return max(0.0, min(1.0, (res.total - 1.0) / 4.0))

    return _score
