"""Tests for Event + EventEmitter. Spec §1, §5.5."""

from __future__ import annotations

import pytest

from escalon.loop.events import EVENT_KINDS, EventEmitter


def test_event_has_monotonic_sequence():
    ev = EventEmitter(loop_id="L1")
    e1 = ev.emit("baseline_scored", {"score": 0.5})
    e2 = ev.emit("iteration_start", {"iter": 1, "parent_version_id": "v0"})
    assert e1.sequence_id == 1
    assert e2.sequence_id == 2
    assert e1.loop_id == "L1"


def test_emit_returns_event_with_ts_and_data():
    ev = EventEmitter(loop_id="L1")
    e = ev.emit("variant_scored", {"version_id": "v1", "score": 0.6, "delta": 0.1})
    assert e.kind == "variant_scored"
    assert e.data["score"] == 0.6
    assert e.ts is not None


def test_replay_returns_events_since_seq():
    ev = EventEmitter(loop_id="L1")
    for i in range(5):
        ev.emit("iteration_start", {"iter": i, "parent_version_id": "v0"})
    since_3 = ev.replay(since_sequence_id=3)
    assert [e.sequence_id for e in since_3] == [4, 5]


def test_event_kind_unknown_rejected():
    ev = EventEmitter(loop_id="L1")
    with pytest.raises(ValueError, match="unknown event kind"):
        ev.emit("not_a_real_kind", {})


def test_all_spec_event_kinds_registered():
    expected = {
        "baseline_scored", "iteration_start", "diagnosis_done",
        "strategy_picked", "variant_built", "variant_build_failed",
        "variant_scored", "variant_accepted", "variant_rejected",
        "layer_advanced", "user_directive", "failure_logged",
        "evaluator_degraded", "regression_detected", "loop_paused",
    }
    assert expected <= set(EVENT_KINDS)
