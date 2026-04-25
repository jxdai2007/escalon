"""Runtime loop state + noise-floor measurement. Spec §6.1."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import mean, stdev

from .cost_meter import CostMeter


@dataclass
class LoopState:
    """Runtime counter object passed to Budget.exhausted().

    Protocol expects: iter_n, total_cost, plateau_counter, elapsed() -> float.
    """

    loop_id: str
    iter_n: int = 0
    plateau_counter: int = 0
    halt_requested: bool = False
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    baseline_sigma: float = 0.0
    cost_meter: CostMeter = field(default_factory=CostMeter)
    current_rubric_version_id: str | None = None
    plateau_proposal_attempted: bool = False

    @property
    def total_cost(self) -> float:
        """Return accumulated cost from the shared CostMeter. Spec §4."""
        return self.cost_meter.total_usd

    def elapsed(self) -> float:
        """Return elapsed seconds since loop start."""
        return (datetime.now(UTC) - self.started_at).total_seconds()


async def measure_noise_floor(
    eval_once: Callable[[], Awaitable[float]], runs: int = 3,
) -> tuple[float, float]:
    """Re-eval `eval_once` `runs` times. Return (mean, stdev).

    Spec §6.1: baseline measurement with 3 evaluations.
    Stdev is the noise floor — thresholds should be >2σ.

    Args:
        eval_once: async callable returning a score.
        runs: number of evaluation runs (default 3).

    Returns:
        (mean_score, standard_deviation). Stdev=0.0 if runs <= 1.
    """
    scores = [await eval_once() for _ in range(runs)]
    m = mean(scores)
    s = stdev(scores) if runs > 1 else 0.0
    return m, s
