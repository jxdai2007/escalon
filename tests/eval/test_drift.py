"""Tests for drift detection between rubric and council per-criterion scoring."""
from __future__ import annotations

import pytest

from escalon.eval.drift import compute_drift, has_persistent_drift


def test_compute_drift_basic():
    rubric = {"clarity": 4.0, "brevity": 3.5, "accuracy": 4.5}
    council = {"clarity": 3.0, "brevity": 3.5, "accuracy": 4.0}
    drift = compute_drift(rubric, council)
    assert drift["clarity"] == pytest.approx(1.0)
    assert drift["brevity"] == pytest.approx(0.0)
    assert drift["accuracy"] == pytest.approx(0.5)


def test_compute_drift_handles_missing_criteria():
    """When a criterion is in one source but not the other, it's omitted from the drift output."""
    rubric = {"clarity": 4.0, "extra": 2.0}
    council = {"clarity": 3.5}
    drift = compute_drift(rubric, council)
    assert "clarity" in drift
    assert "extra" not in drift


def test_compute_drift_empty_inputs():
    assert compute_drift({}, {}) == {}
    assert compute_drift({"a": 1.0}, {}) == {}
    assert compute_drift({}, {"a": 1.0}) == {}


def test_has_persistent_drift_above_threshold():
    """Drift > threshold for >= min_count traces returns the criterion name."""
    layer_drifts = [
        {"clarity": 0.8, "brevity": 0.2},
        {"clarity": 0.7, "brevity": 0.1},
        {"clarity": 0.9, "brevity": 0.3},
    ]
    drifted = has_persistent_drift(layer_drifts, threshold=0.6, min_count=3)
    assert "clarity" in drifted
    assert "brevity" not in drifted


def test_has_persistent_drift_below_min_count():
    """If only 1 of 3 traces drifts on a criterion (< min_count=2), it's not persistent."""
    layer_drifts = [
        {"clarity": 0.8},
        {"clarity": 0.2},
        {"clarity": 0.1},
    ]
    drifted = has_persistent_drift(layer_drifts, threshold=0.6, min_count=2)
    assert "clarity" not in drifted


def test_has_persistent_drift_exactly_at_threshold_is_not_drifted():
    """Strict greater-than: a value exactly == threshold is NOT counted as drifted."""
    layer_drifts = [{"x": 0.6}, {"x": 0.6}, {"x": 0.6}]
    drifted = has_persistent_drift(layer_drifts, threshold=0.6, min_count=1)
    assert "x" not in drifted


def test_has_persistent_drift_default_thresholds():
    """Defaults are sensible for the 0-5 scale (or 0-1 — whichever the caller passes)."""
    # Defaults per spec: threshold=0.6, min_count=3
    layer_drifts = [{"x": 0.7}] * 3
    drifted = has_persistent_drift(layer_drifts)
    assert "x" in drifted


def test_has_persistent_drift_empty_returns_empty():
    assert has_persistent_drift([]) == []
