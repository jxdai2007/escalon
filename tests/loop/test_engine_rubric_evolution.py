"""Tests for engine-level rubric evolution at layer-boundary (Phase 4b).

Covers: drift signal collection from per-trace metadata, gentle evolution call,
rubric_versions persistence, rubric_evolved event emission.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from escalon.api.models import Rubric, RubricCriterion
from escalon.loop.storage import init_schema, insert_loop, load_rubric_versions


@pytest.fixture
def db_path(tmp_path):
    p = tmp_path / "loops.db"
    conn = sqlite3.connect(p, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    conn.close()
    return str(p)


def test_compute_layer_drift_helper_exists():
    """A helper that turns layer traces into a list of per-trace drift dicts."""
    from escalon.loop.engine import _compute_layer_drift_signal

    # Each trace has eval_metadata with both 'per_criterion_rubric' and 'per_criterion_council'
    layer_traces = [
        {
            "eval_metadata": {
                "per_criterion_rubric": {"clarity": 4.0, "brevity": 3.0},
                "per_criterion_council": {"clarity": 3.0, "brevity": 3.5},
            }
        },
        {
            "eval_metadata": {
                "per_criterion_rubric": {"clarity": 4.5, "brevity": 3.0},
                "per_criterion_council": {"clarity": 3.0, "brevity": 3.0},
            }
        },
    ]
    layer_drifts = _compute_layer_drift_signal(layer_traces)
    assert len(layer_drifts) == 2
    assert layer_drifts[0]["clarity"] == pytest.approx(1.0)
    assert layer_drifts[0]["brevity"] == pytest.approx(0.5)


def test_compute_layer_drift_skips_traces_without_both_signals():
    """Traces missing rubric or council per-criterion are skipped — no drift entry."""
    from escalon.loop.engine import _compute_layer_drift_signal

    layer_traces = [
        {"eval_metadata": {"per_criterion_rubric": {"a": 4.0}}},  # council missing
        {"eval_metadata": {"per_criterion_council": {"a": 3.0}}},  # rubric missing
        {
            "eval_metadata": {
                "per_criterion_rubric": {"a": 4.0},
                "per_criterion_council": {"a": 3.0},
            }
        },
    ]
    layer_drifts = _compute_layer_drift_signal(layer_traces)
    assert len(layer_drifts) == 1
    assert layer_drifts[0]["a"] == pytest.approx(1.0)


def test_layer_drift_no_signals_returns_empty():
    from escalon.loop.engine import _compute_layer_drift_signal
    assert _compute_layer_drift_signal([]) == []
    assert _compute_layer_drift_signal([{"eval_metadata": {}}]) == []


def test_persist_rubric_evolution_creates_version_row(db_path):
    """The engine helper that persists a new rubric version writes to rubric_versions table."""
    from escalon.loop.engine import _persist_rubric_evolution

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    insert_loop(
        conn, loop_id="L1", agent_id="solo_generic",
        mode="one_shot", budget_json="{}", continues_from_loop_id=None,
    )

    new_rubric = Rubric(criteria=[
        RubricCriterion(name="clarity", description="updated", weight=0.5),
        RubricCriterion(name="brevity", description="same", weight=0.5),
    ])
    drift_summary = {"clarity": 0.7}

    version_id = _persist_rubric_evolution(
        conn,
        loop_id="L1",
        new_rubric=new_rubric,
        parent_version_id=None,
        layer_introduced=1,
        generated_from="gentle_drift",
        council_drift_summary=drift_summary,
    )
    conn.close()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    versions = load_rubric_versions(conn, loop_id="L1")
    conn.close()

    assert len(versions) == 1
    v = versions[0]
    assert v["id"] == version_id
    assert v["loop_id"] == "L1"
    assert v["layer_introduced"] == 1
    assert v["generated_from"] == "gentle_drift"
    criteria = json.loads(v["criteria_json"])["criteria"]
    assert any(c["name"] == "clarity" and c["description"] == "updated" for c in criteria)
    drift = json.loads(v["council_drift_summary_json"])
    assert drift["clarity"] == 0.7
