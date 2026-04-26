"""Test new event kinds for agentic selector (Task 5)."""
from __future__ import annotations

import pytest

from escalon.loop.events import EVENT_KINDS, EventEmitter


def test_selector_thought_kind_in_roster():
    assert "selector_thought" in EVENT_KINDS, "selector_thought missing from EVENT_KINDS"


def test_step_budget_exceeded_kind_in_roster():
    assert "step_budget_exceeded" in EVENT_KINDS, "step_budget_exceeded missing from EVENT_KINDS"


def test_selector_thought_emittable():
    emitter = EventEmitter(loop_id="test-loop")
    event = emitter.emit("selector_thought", {"iter_n": 1, "step": 3, "content": "Looking up..."})
    assert event.kind == "selector_thought"


def test_step_budget_exceeded_emittable():
    emitter = EventEmitter(loop_id="test-loop")
    event = emitter.emit("step_budget_exceeded", {"iter_n": 1, "steps_used": 10})
    assert event.kind == "step_budget_exceeded"


def test_unknown_kind_rejected():
    emitter = EventEmitter(loop_id="test-loop")
    with pytest.raises(ValueError, match="unknown event kind"):
        emitter.emit("totally_made_up", {})
