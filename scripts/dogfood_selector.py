"""Smoke-test meta-selector: given arch+diagnosis+rubric, Opus picks strategies.

Expected: pick targets high-blame block. Strategy appropriate for archetype.
Cost: ~$0.03 (1 Opus call).
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.api.models import (
    ArchProfile,
    BlockBlame,
    Diagnosis,
    FailureMode,
    Rubric,
    RubricCriterion,
)
from escalon.eval.client import LLMClient
from escalon.introspect.selector import select_strategies
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    arch = ArchProfile(
        archetype="multi-agent",
        num_blocks=3,
        num_tools=0,
        max_context_len=4096,
        avg_tokens_per_run=1200,
        avg_turns=3,
    )
    diagnosis = Diagnosis(
        failure_modes=[
            FailureMode(
                component="coder",
                symptom="frequent off-by-one errors",
                severity="high",
            ),
        ],
        block_blame=[
            BlockBlame(block_id="coder", rank_share=0.68),
            BlockBlame(block_id="planner", rank_share=0.21),
            BlockBlame(block_id="tester", rank_share=0.11),
        ],
        root_cause="coder struggles with edge cases in iterating over input",
    )
    rubric = Rubric(
        criteria=[
            RubricCriterion(
                name="correctness",
                description="passes unit tests",
                weight=0.7,
            ),
            RubricCriterion(
                name="style",
                description="idiomatic python",
                weight=0.3,
            ),
        ]
    )

    response = await select_strategies(
        arch=arch,
        diagnosis=diagnosis,
        rubric=rubric,
        task_properties={"pure_verification"},
        client=client,
        max_picks=3,
    )

    picks = response.picks
    print(f"Got {len(picks)} picks:")
    for p in picks:
        print(f"  - strategy={p.strategy} target={p.target} gain={p.expected_gain}")
        print(f"    rationale: {p.rationale[:200]}")
    print(f"Cost: ${cm.total_usd:.4f}")

    if not picks:
        print("FAIL: no picks")
        return 1

    top_pick = picks[0]

    # Sanity checks
    if top_pick.target == "coder":
        print("OK top pick targets highest-blame block (coder)")
    else:
        print(
            f"OK with concerns: top pick targets {top_pick.target!r}, not coder (highest blame)"
        )

    # task_properties has "pure_verification" → self-refine is FORBIDDEN (per DESIGN Appendix F)
    if top_pick.strategy == "self-refine":
        print(
            "FAIL: top pick is self-refine, which is FORBIDDEN for pure_verification tasks"
        )
        return 1

    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
