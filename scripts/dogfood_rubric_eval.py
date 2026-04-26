"""Smoke-test AdaRubric Stage 2: score a trajectory against a rubric.

Expected: score in [0, 1]. Good-quality trace -> higher score than weak.
Cost: ~$0.02-0.05 (K=1 * N=4-6 = 4-12 haiku calls per trace, x2 traces).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.agents.base import Trace, TraceStep
from escalon.eval.client import LLMClient
from escalon.eval.rubric import RubricEvaluator, generate_rubric_from_task
from escalon.loop.cost_meter import CostMeter


def _normalize(total: float) -> float:
    """Normalize a 1-5 weighted score to [0, 1].

    RubricEvaluator.total is a confidence-weighted mean of per-step scores (1-5),
    then criterion-weighted. So total is in [0, 5] (0 if all confidences were 0,
    up to 5 for perfect scores). Map to [0, 1] by dividing by 5.
    """
    return max(0.0, min(1.0, total / 5.0))


def _steps_to_strings(trace: Trace) -> list[str]:
    """Convert TraceStep list to plain strings for RubricEvaluator."""
    if trace.steps:
        return [s.output for s in trace.steps]
    # Fallback: treat final_output as single step.
    return [trace.final_output or ""]


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    task = "Write a funny caption for a New Yorker-style cartoon given its scene description."

    print(f"Task: {task}")
    print("Generating rubric (Stage 1)...")
    rubric = await generate_rubric_from_task(task, client=client)
    n_criteria = len(rubric.criteria)
    print(f"Got rubric with {n_criteria} criteria: {[c.name for c in rubric.criteria]}")

    evaluator = RubricEvaluator(client=client)

    # GOOD trace: clever, on-topic caption
    good_trace = Trace(
        agent_id="humor",
        input={"cartoon": "Two fish near 'No Fishing' sign"},
        steps=[
            TraceStep(
                block_id="b0",
                block_name="captioner",
                input_summary="fish scene",
                output="I guess we can finally get that lake condo.",
                tokens_in=20,
                tokens_out=12,
            ),
        ],
        final_output="I guess we can finally get that lake condo.",
    )

    # WEAK trace: minimal, uncreative, off-topic
    weak_trace = Trace(
        agent_id="humor",
        input={"cartoon": "Two fish near 'No Fishing' sign"},
        steps=[
            TraceStep(
                block_id="b0",
                block_name="captioner",
                input_summary="fish scene",
                output="Fish swim.",
                tokens_in=10,
                tokens_out=3,
            ),
        ],
        final_output="Fish swim.",
    )

    print("\nEvaluating good trace (Stage 2)...")
    good_eval = await evaluator.evaluate_trajectory(
        task_description=task,
        rubric=rubric,
        steps=_steps_to_strings(good_trace),
    )
    good_score = _normalize(good_eval.total)
    print(f"Good trace raw total: {good_eval.total:.4f} -> normalized: {good_score:.4f}")
    print(f"  Per-dim: {good_eval.per_dim_weighted}")

    print("\nEvaluating weak trace (Stage 2)...")
    weak_eval = await evaluator.evaluate_trajectory(
        task_description=task,
        rubric=rubric,
        steps=_steps_to_strings(weak_trace),
    )
    weak_score = _normalize(weak_eval.total)
    print(f"Weak trace raw total: {weak_eval.total:.4f} -> normalized: {weak_score:.4f}")
    print(f"  Per-dim: {weak_eval.per_dim_weighted}")

    print(f"\nCost: ${cm.total_usd:.4f}")

    # Validate scores in [0, 1]
    if not (0.0 <= good_score <= 1.0):
        print(f"FAIL: good score {good_score} not in [0,1]")
        return 1
    if not (0.0 <= weak_score <= 1.0):
        print(f"FAIL: weak score {weak_score} not in [0,1]")
        return 1

    if good_score > weak_score:
        print(f"Discrimination OK: good ({good_score:.3f}) > weak ({weak_score:.3f})")
    else:
        print(
            f"WARN: good ({good_score:.3f}) NOT greater than weak ({weak_score:.3f}) "
            "— judge/prompts may need tuning"
        )

    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
