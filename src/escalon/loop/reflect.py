"""Reflection module — between-iteration self-questioning.

Phase 6 / D1: After each iteration, the engine emits a structured ReflectionNote
that summarizes what happened, what the diagnosis flagged, and a hypothesis to
test next. The engine emits this as a `reflection_emitted` event for the SSE
stream so the UI can show "what is the loop thinking" between layers.

Pure-function design — no LLM call here. The synthesis is deterministic from
the inputs so it's cheap, testable, and survives offline mode. A richer
LLM-powered reflector can swap in later by accepting the same signature.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ReflectionNote:
    iter_n: int
    summary: str
    diagnosis_root_cause: str
    last_pick: dict[str, Any]
    last_delta: float
    next_hypothesis: str
    plateau_pressure: int = 0  # plateau counter at time of reflection
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "iter_n": self.iter_n,
            "summary": self.summary,
            "diagnosis_root_cause": self.diagnosis_root_cause,
            "last_pick": self.last_pick,
            "last_delta": self.last_delta,
            "next_hypothesis": self.next_hypothesis,
            "plateau_pressure": self.plateau_pressure,
            "extras": self.extras,
        }


def synthesize_reflection(
    *,
    iter_n: int,
    diagnosis_root_cause: str,
    last_pick: dict[str, Any] | None,
    last_delta: float,
    accepted: bool,
    plateau_counter: int,
    recent_strategies: list[str] | None = None,
) -> ReflectionNote:
    """Build a structured reflection from the iteration's signals.

    The summary describes what happened, the next_hypothesis nudges what to try
    next based on whether we accepted, the plateau pressure, and the recent
    strategy fingerprint. The meta-selector reads diagnosis directly — this is
    SSE narration, not a control signal.
    """
    pick = last_pick or {}
    strategy = pick.get("strategy") or "unknown"
    target = pick.get("target") or "unspecified"

    if accepted:
        summary = (
            f"iter {iter_n}: accepted variant via {strategy} on {target} "
            f"(Δ=+{last_delta:.3f})."
        )
    else:
        summary = (
            f"iter {iter_n}: rejected variant via {strategy} on {target} "
            f"(Δ={last_delta:+.3f}). Plateau pressure now {plateau_counter}."
        )

    fingerprint = list(recent_strategies or [])[-3:]
    repeating = len(fingerprint) >= 2 and len(set(fingerprint)) == 1

    if accepted:
        next_hypothesis = (
            f"Same family of changes is paying off — try a finer-grained "
            f"variant of {strategy} or compose with a complementary one."
        )
    elif repeating:
        next_hypothesis = (
            f"Strategy {strategy} repeated {len(fingerprint)}× without lift — "
            f"diversify away from this family, prefer a different target or "
            f"composition."
        )
    elif plateau_counter >= 1:
        next_hypothesis = (
            f"Plateau pressure rising — broaden search; try a strategy that "
            f"targets {diagnosis_root_cause or 'the diagnosed weakness'} "
            f"directly rather than refining what just failed."
        )
    else:
        next_hypothesis = (
            f"One miss is just signal — keep exploring with related picks, "
            f"track if rejections cluster on the same target."
        )

    return ReflectionNote(
        iter_n=iter_n,
        summary=summary,
        diagnosis_root_cause=diagnosis_root_cause,
        last_pick=pick,
        last_delta=last_delta,
        next_hypothesis=next_hypothesis,
        plateau_pressure=plateau_counter,
        extras={"recent_strategies": fingerprint, "repeating_family": repeating},
    )
