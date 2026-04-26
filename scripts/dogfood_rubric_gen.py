"""Smoke-test AdaRubric Stage 1: task description -> rubric criteria.

Expected: 3-6 criteria with weights summing to ~1.0 (normalized).
Cost: ~$0.02 (1-2 Sonnet calls via OpenRouter).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.eval.client import LLMClient
from escalon.eval.rubric import generate_rubric_from_task
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    task = "Write a funny caption for a New Yorker-style cartoon given its scene description."

    print(f"Task: {task}")
    print("Generating rubric...")

    rubric = await generate_rubric_from_task(task, client=client)

    print(f"\nRubric: {rubric}")
    print(f"\nCost: ${cm.total_usd:.4f}")

    criteria = rubric.criteria

    if not criteria or len(criteria) < 3:
        print(f"FAIL: insufficient criteria ({len(criteria) if criteria else 0})")
        return 1

    total_weight = sum(c.weight for c in criteria)

    print(f"\n--- Criteria ({len(criteria)}) ---")
    for c in criteria:
        print(f"  [{c.weight:.4f}] {c.name}: {c.description[:80]}")

    if abs(total_weight - 1.0) > 0.15:
        print(f"WARN: weights sum to {total_weight:.3f} (expected ~1.0) — may need normalization")
    else:
        print(f"\nweights sum to {total_weight:.4f} OK")

    print(f"{len(criteria)} criteria generated")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
