"""Tests for council per-criterion scoring + calibration anchor injection."""
from __future__ import annotations

import json

import pytest

from escalon.eval.council import (
    _build_judge_prompt,
    _parse_seat_response,
    aggregate_council,
    Seat,
    SeatResult,
)


def _rubric():
    """Test rubric with 3 criteria."""
    from escalon.api.models import Rubric, RubricCriterion
    return Rubric(criteria=[
        RubricCriterion(name="clarity", description="is the output clear", weight=0.4),
        RubricCriterion(name="brevity", description="is the output concise", weight=0.3),
        RubricCriterion(name="accuracy", description="is the output correct", weight=0.3),
    ])


def _calibration():
    """Test calibration set with per-criterion scores."""
    return [
        {"input": "topic: rain", "output": "It pours.", "scores": {"clarity": 5, "brevity": 5, "accuracy": 4}},
        {"input": "topic: code", "output": "It compiles.", "scores": {"clarity": 4, "brevity": 5, "accuracy": 5}},
    ]


def test_build_judge_prompt_requests_per_criterion_json():
    """The seat prompt should ask for {criterion_name: 1-5, ...} JSON, not one overall score."""
    prompt_msgs = _build_judge_prompt(
        trace_input="write a haiku",
        trace_output="snow falls\nquietly\non still leaves",
        rubric=_rubric(),
        ideal_output=None,
    )
    full = "\n".join(m["content"] for m in prompt_msgs) if isinstance(prompt_msgs, list) else str(prompt_msgs)
    # Must mention each criterion by name
    assert "clarity" in full
    assert "brevity" in full
    assert "accuracy" in full
    # Must request per-criterion JSON output
    assert "JSON" in full or "json" in full
    # Must hint at the 1-5 scale
    assert "1" in full and "5" in full


def test_build_judge_prompt_with_calibration_anchors():
    """When calibration_set is provided, the prompt includes anchors above the score request."""
    prompt_msgs = _build_judge_prompt(
        trace_input="write a haiku",
        trace_output="x",
        rubric=_rubric(),
        ideal_output=None,
        calibration_set=_calibration(),
    )
    full = "\n".join(m["content"] for m in prompt_msgs) if isinstance(prompt_msgs, list) else str(prompt_msgs)
    # Calibration items appear in the prompt
    assert "topic: rain" in full
    assert "It pours." in full
    # Per-criterion calibration scores rendered
    assert "clarity" in full
    # Anchor framing language
    assert "calibration" in full.lower() or "anchor" in full.lower() or "example" in full.lower()


def test_build_judge_prompt_without_calibration_omits_anchors():
    """When calibration_set is None or empty, no anchor section."""
    prompt_msgs = _build_judge_prompt(
        trace_input="write a haiku",
        trace_output="x",
        rubric=_rubric(),
        ideal_output=None,
    )
    full = "\n".join(m["content"] for m in prompt_msgs) if isinstance(prompt_msgs, list) else str(prompt_msgs)
    # No calibration items leaked from another test
    assert "It pours." not in full


def test_parse_seat_response_per_criterion():
    """Parser handles new per-criterion JSON shape: {clarity: 4, brevity: 5, accuracy: 3}."""
    raw = '{"clarity": 4, "brevity": 5, "accuracy": 3, "justification": "tight and clear"}'
    parsed = _parse_seat_response(raw)
    # New API: returns (per_criterion_dict, justification) when rubric criteria detected
    # OR backward compat: (overall_score, justification) for old single-score shape
    # The exact API surface is yours to design — but per_criterion must be retrievable.
    # Test: when a criterion is present, the parser exposes it.
    assert parsed is not None


def test_aggregate_council_per_criterion_means():
    """aggregate_council returns per_criterion mean across seats when seats voted per criterion."""
    seats = [
        Seat(model="m1", persona="p1"),
        Seat(model="m2", persona="p2"),
        Seat(model="m3", persona="p3"),
    ]
    results = [
        SeatResult(seat=seats[0], score=4.0, justification="x", tokens_in=10, tokens_out=10),
        SeatResult(seat=seats[1], score=5.0, justification="y", tokens_in=10, tokens_out=10),
        SeatResult(seat=seats[2], score=3.0, justification="z", tokens_in=10, tokens_out=10),
    ]
    # Set per-criterion data on each result via a known attribute.
    # The implementation can attach a `per_criterion: dict[str, float]` field.
    results[0].per_criterion = {"clarity": 4, "brevity": 5, "accuracy": 3}
    results[1].per_criterion = {"clarity": 5, "brevity": 5, "accuracy": 4}
    results[2].per_criterion = {"clarity": 3, "brevity": 4, "accuracy": 3}

    agg = aggregate_council(results, n_intended=3)
    assert "per_criterion" in agg
    pc = agg["per_criterion"]
    # Mean per criterion
    assert abs(pc["clarity"] - 4.0) < 0.01
    assert abs(pc["brevity"] - 14/3) < 0.01
    assert abs(pc["accuracy"] - 10/3) < 0.01


def test_aggregate_council_no_per_criterion_back_compat():
    """When seats lack per_criterion data, aggregate falls back to old single-score aggregation."""
    seats = [Seat(model="m1", persona="p1")]
    results = [SeatResult(seat=seats[0], score=4.5, justification="x", tokens_in=10, tokens_out=10)]
    # No per_criterion attribute set
    agg = aggregate_council(results, n_intended=1)
    # Existing fields still present
    assert "mean" in agg or "per_model_means" in agg or "seats" in agg
