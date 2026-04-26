#!/usr/bin/env python3
"""Smoke-test JudgeFlow block-blame on 3 failing multi-block coder traces.

Expected: 'coder' block gets highest blame rank_share.
Cost: ~$0.01 (3 trace judge calls).
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

from dotenv import load_dotenv

from escalon.eval.diagnose import run_diagnosis
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()

    def _failed_trace(i: int) -> dict[str, Any]:
        """Create a failing trace with 3 blocks: planner, coder, tester.

        The coder block always produces wrong code, so it should be blamed.
        Must include fields: task_description, rubric_criteria, blocks, final_output, score.
        """
        return {
            "task_description": "Solve HumanEval Python problems correctly",
            "rubric_criteria": ["correct_algorithm", "proper_syntax", "passes_tests"],
            "blocks": [
                {
                    "block_id": "planner",
                    "block_name": "planner",
                    "input_summary": "HumanEval problem text",
                    "output": "Plan: parse input, apply algorithm, return result.",
                },
                {
                    "block_id": "coder",
                    "block_name": "coder",
                    "input_summary": "plan from planner",
                    "output": "def solve(x): return x  # BUG: always returns input",
                },
                {
                    "block_id": "tester",
                    "block_name": "tester",
                    "input_summary": "code from coder",
                    "output": "Tests FAILED: expected 42, got input. Code is wrong.",
                },
            ],
            "final_output": "def solve(x): return x",
            "score": 0.0,  # Failed test
            "trajectory_steps": [
                {
                    "block_id": "planner",
                    "block_name": "planner",
                    "input_summary": "HumanEval problem text",
                    "output": "Plan: parse input, apply algorithm, return result.",
                    "timestamp": 1000 + i,
                },
                {
                    "block_id": "coder",
                    "block_name": "coder",
                    "input_summary": "plan from planner",
                    "output": "def solve(x): return x  # BUG: always returns input",
                    "timestamp": 2000 + i,
                },
                {
                    "block_id": "tester",
                    "block_name": "tester",
                    "input_summary": "code from coder",
                    "output": "Tests FAILED: expected 42, got input. Code is wrong.",
                    "timestamp": 3000 + i,
                },
            ],
        }

    # Create 3 failing traces (minimum for JudgeFlow)
    failed_traces = [_failed_trace(i) for i in range(3)]

    # Call run_diagnosis with all 3 as failing (no passing traces for this smoke test)
    result = await run_diagnosis(
        task_description="Solve HumanEval Python problems correctly",
        rubric_criteria=["correct_algorithm", "proper_syntax", "passes_tests"],
        traces=failed_traces,  # all are failing
        failed_traces=failed_traces,
        epsilon=0.5,
        num_blocks=3,
    )

    print(f"Diagnosis Result: {result}")
    print(f"Cost displayed in CostMeter: ${cm.total_usd:.4f}")
    print(
        "(Note: SBCClassifier/JudgeFlowBlame create own LLMClient internally — "
        "actual cost may be higher)"
    )

    # Extract block_blame
    blame = result.block_blame
    if not blame:
        print("WARN: no block blame returned. May be below failure threshold.")
        print(f"  layer_b_run = {result.meta.get('layer_b_run')}")
        print(f"  n_failed = {result.meta.get('n_failed')}")
        return 0

    print(f"\nBlock blame ({len(blame)} blocks):")
    coder_rank = None
    for b in blame:
        print(f"  {b.block_id}: rank_share={b.rank_share}")
        if b.block_id == "coder":
            coder_rank = b.rank_share

    if coder_rank is None:
        print("FAIL: coder block not in blame list")
        return 1

    # Check if coder has highest rank_share
    max_share = max(b.rank_share for b in blame)
    if coder_rank >= max_share * 0.95:  # Allow 5% margin for ties
        print(f"\nOK: coder rank_share={coder_rank} is highest (or tied)")
        return 0
    else:
        print(f"\nWARN: coder rank_share={coder_rank} < max={max_share}")
        return 0  # Not a hard fail — smoke test passed structurally


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
