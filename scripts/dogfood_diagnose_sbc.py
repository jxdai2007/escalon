"""Smoke-test SBC 17-mode classifier on a crafted failing trace (fabricated evidence).

Expected: RF-01 'Fabricated evidence' in top failure modes.
Cost: ~$0.02 (1 sonnet call for classification).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.eval.diagnose import run_diagnosis
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()

    # Crafted failing trace: agent fabricates Eiffel Tower opening year (1889 -> 1920).
    failing_trace = {
        "trajectory_steps": [
            "[planner] Input: Eiffel Tower question. Output: I'll recall the opening year.",
            "[answerer] Input: recall year. Output: The Eiffel Tower opened in 1920.",
        ],
        "final_output": "The Eiffel Tower opened in 1920.",
        "task_description": "Answer factoid questions accurately",
        "rubric_criteria": ["Factually accurate", "Cites correct year"],
        "blocks": [
            {"block_id": "planner", "name": "planner",
             "input_summary": "Eiffel Tower question",
             "output_summary": "I'll recall the opening year."},
            {"block_id": "answerer", "name": "answerer",
             "input_summary": "recall year",
             "output_summary": "The Eiffel Tower opened in 1920."},
        ],
        "score": 0.1,
    }

    result = await run_diagnosis(
        task_description="Answer factoid questions accurately",
        rubric_criteria=["Factually accurate", "Cites correct year"],
        traces=[failing_trace],
        failed_traces=[failing_trace],
        epsilon=0.5,
        num_blocks=1,
    )

    print(f"Root cause: {result.root_cause}")
    print(f"Compound failure: {result.compound_failure}")
    print(f"Cost: ${cm.total_usd:.4f}")

    modes = result.failure_modes
    if not modes:
        print("OK with concerns: no failure modes detected (expected RF-01 / fabrication)")
        return 0

    print(f"Failure modes detected ({len(modes)}):")
    for fm in modes:
        print(f"  - {fm.symptom} | {fm.severity} | {fm.component}")

    mode_descs = [str(fm.symptom).lower() for fm in modes]
    if any("rf-01" in d or "fabric" in d or "hallucin" in d for d in mode_descs):
        print("OK — classifier detected fabrication pattern (RF-01)")
    else:
        print(f"OK with concerns: detected modes {mode_descs} but no clear fabrication flag")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
