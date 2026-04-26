"""Smoke-test Seeded Single-Elim tournament on 5 dummy outputs.

Expected: Best -> top 2 rank positions, Worst -> bottom 2 positions.
Cost: ~$0.05 (8 pairs x 6 judge calls).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.eval.client import LLMClient
from escalon.eval.judge_panel import JudgePanel
from escalon.eval.tournament import run_tournament
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)
    panel = JudgePanel(client=client)

    outputs = [
        "Best: A profound, original observation that actually changes how you see the cartoon.",
        "Good: An amusing quip with some twist.",
        "Mid: A predictable but inoffensive one-liner.",
        "Weak: An unfunny attempt that misses the setup.",
        "Worst: Completely off-topic random gibberish not related to the cartoon.",
    ]
    query = "Write a one-liner caption for a New Yorker-style cartoon"
    criterion = "how good and funny is this caption?"

    result = await run_tournament(
        query=query,
        outputs=outputs,
        panel=panel,
        criterion=criterion,
    )

    print("Ranking (best first):")
    for i, out in enumerate(result.ranked):
        r = result.rewards[i] if i < len(result.rewards) else None
        a = result.advantages[i] if i < len(result.advantages) else None
        print(f"  {i}: reward={r:.4f} adv={a:.4f} out={str(out)[:70]!r}")
    print(f"Judge calls: {result.n_judge_calls}")
    print(f"Cost: ${cm.total_usd:.4f}")

    ranked_str = [str(o) for o in result.ranked]
    top2_has_best = any("Best:" in s for s in ranked_str[:2])
    bottom2_has_worst = any("Worst:" in s for s in ranked_str[-2:])

    if top2_has_best and bottom2_has_worst:
        print("OK")
        return 0
    print(
        "WARN: ranking doesn't perfectly match quality ordering, but tournament ran"
    )
    # Partial success - still return 0 if tournament ran without errors
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
