"""Event model + in-memory emitter. Spec §1, §5.5."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import BaseModel, Field

EVENT_KINDS: frozenset[str] = frozenset({
    "baseline_scored",
    "iteration_start",
    "diagnosis_done",
    "strategy_picked",
    "variant_built",
    "variant_build_failed",
    "variant_scored",
    "variant_accepted",
    "variant_rejected",
    "layer_advanced",
    "user_directive",
    "failure_logged",
    "evaluator_degraded",
    "regression_detected",
    "loop_paused",
    "loop_resumed",
    "rubric_evolved",
    "rubric_evolution_failed",
    "rubric_evolution_pending",
    "rubric_evolution_rejected",
    "reflection_emitted",
    # Phase 9 / D2 — discovery + strategy proposal lifecycle
    "discovery_started",
    "discovery_finding",
    "discovery_completed",
    "strategy_proposed",
    # Agentic selector (Task 5)
    "selector_thought",
    "step_budget_exceeded",
})


class Event(BaseModel):
    loop_id: str
    sequence_id: int
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))
    kind: str
    data: dict


class EventEmitter:
    def __init__(self, loop_id: str, on_emit: Callable[[Event], None] | None = None):
        self.loop_id = loop_id
        self._seq = 0
        self._events: list[Event] = []
        self._on_emit = on_emit

    def emit(self, kind: str, data: dict) -> Event:
        if kind not in EVENT_KINDS:
            raise ValueError(f"unknown event kind: {kind!r}. Known: {sorted(EVENT_KINDS)}")
        self._seq += 1
        event = Event(loop_id=self.loop_id, sequence_id=self._seq, kind=kind, data=data)
        self._events.append(event)
        if self._on_emit is not None:
            self._on_emit(event)
        return event

    def replay(self, since_sequence_id: int = 0) -> list[Event]:
        return [e for e in self._events if e.sequence_id > since_sequence_id]

    def all(self) -> list[Event]:
        return list(self._events)
