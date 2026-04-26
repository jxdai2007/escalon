"""Smoke-test 3-judge panel (PoLL + MT-Bench position-swap) on clearly good vs bad outputs.

Expected: panel returns verdict=A with reasonable confidence.
Cost: ~$0.01 (3 judges x 2 orderings x ~$0.001 each).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.eval.client import LLMClient
from escalon.eval.judge_panel import JudgePanel
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    # Obviously funnier vs flat -- panel should prefer A
    output_a = (
        "Two fish swim past a 'No Fishing' sign. "
        "One says to the other: 'I guess we can finally get that lake condo.'"
    )
    output_b = "Fish are swimming. There is a sign."
    query = "Caption a cartoon of fish swimming past a No Fishing sign."
    criterion = "humor -- is the caption actually funny and surprising?"

    # Use default JUDGE_PANEL_MODELS from config (3-family panel)
    panel = JudgePanel(client=client)

    result = await panel.pairwise(
        query=query,
        output_a=output_a,
        output_b=output_b,
        criterion=criterion,
    )

    print(f"Result: {result}")
    print(f"Cost: ${cm.total_usd:.4f}")
    print(f"Verdict: {result.verdict}")
    print(f"Confidence: {result.confidence:.2f}")
    print(f"Swap bias rate: {result.swap_bias_rate:.2f}")
    print("Per-judge:")
    for j in result.per_judge:
        print(f"  {j}")

    if result.verdict not in ("A", "B", "tie"):
        print(f"FAIL: unexpected verdict {result.verdict!r}")
        return 1

    if result.verdict == "A":
        print("OK -- panel chose the better output")
        return 0
    if result.verdict == "tie":
        print("OK with concerns -- tie (may indicate swap sensitivity)")
        return 0
    print("FAIL: panel chose worse output")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
