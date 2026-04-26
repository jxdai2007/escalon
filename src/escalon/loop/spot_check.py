"""Regression spot-check. Spec §6.5.

After a variant is accepted, re-evaluate it on 5 random samples. If the score drops
more than 2σ below the claimed post-eval score, flag as a regression and revert.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from statistics import mean
from typing import Any


async def spot_check_ok(
    *,
    samples: list[dict[str, Any]],
    claimed_score: float,
    eval_sample: Callable[[dict[str, Any]], Awaitable[float]],
    noise_sigma: float,
    k_sigma: float = 2.0,
) -> tuple[bool, str]:
    """Return (ok, reason). eval_sample must return a rubric score for one example."""
    scores = [await eval_sample(s) for s in samples]
    observed = mean(scores) if scores else 0.0
    threshold = claimed_score - k_sigma * noise_sigma
    if observed < threshold:
        return False, (
            f"observed {observed:.3f} below threshold "
            f"{threshold:.3f} (claimed {claimed_score:.3f}, sigma={noise_sigma:.3f})"
        )
    return True, ""
