"""Tests for v2 insert_loop + load_loop_meta + rubric_version helpers."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from escalon.loop.storage import (
    init_schema, insert_loop, load_loop_meta,
    insert_rubric_version, load_rubric_versions,
    set_pending_directive, pop_pending_directive,
)


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_insert_loop_with_v2_fields(conn):
    insert_loop(
        conn, loop_id="L1", agent_id="solo_generic",
        mode="one_shot", budget_json='{"max_iterations": 10}',
        continues_from_loop_id=None,
        name="my-loop",
        task_description="write haikus",
        agent_spec_json='{"agent_id": "solo_generic"}',
        eval_batch_json='[{"input": "spring"}]',
        style_examples_json='["snow / settles / silently"]',
        bad_examples_json='["roses are red"]',
        values_text="brevity, surprise",
        calibration_set_json='[{"input": "x", "output": "y", "scores": {"brevity": 5}}]',
    )
    meta = load_loop_meta(conn, loop_id="L1")
    assert meta is not None
    assert meta["name"] == "my-loop"
    assert meta["task_description"] == "write haikus"
    assert json.loads(meta["agent_spec_json"])["agent_id"] == "solo_generic"
    assert json.loads(meta["calibration_set_json"])[0]["scores"]["brevity"] == 5
    assert meta["values_text"] == "brevity, surprise"


def test_load_loop_meta_returns_none_for_unknown(conn):
    assert load_loop_meta(conn, loop_id="DOES-NOT-EXIST") is None


def test_insert_loop_legacy_shape_still_works(conn):
    """Pre-v2 callers pass only the original 5 args. Must not break."""
    insert_loop(
        conn, loop_id="L2", agent_id="humor",
        mode="one_shot", budget_json='{}',
        continues_from_loop_id=None,
    )
    meta = load_loop_meta(conn, loop_id="L2")
    assert meta is not None
    assert meta["agent_id"] == "humor"
    assert meta["agent_spec_json"] is None
    assert meta["calibration_set_json"] is None


def test_rubric_version_persistence(conn):
    insert_loop(conn, loop_id="L3", agent_id="solo_generic",
                mode="one_shot", budget_json="{}", continues_from_loop_id=None)
    insert_rubric_version(
        conn, version_id="v0", loop_id="L3", parent_version_id=None,
        layer_introduced=0,
        criteria_json='{"criteria": [{"name": "x", "description": "y", "weight": 1.0}]}',
        generated_from="baseline",
        council_drift_summary_json=None,
    )
    insert_rubric_version(
        conn, version_id="v1", loop_id="L3", parent_version_id="v0",
        layer_introduced=2,
        criteria_json='{"criteria": []}',
        generated_from="gentle_drift",
        council_drift_summary_json='{"x": 0.7}',
    )
    versions = load_rubric_versions(conn, loop_id="L3")
    assert len(versions) == 2
    assert versions[0]["id"] == "v0"
    assert versions[1]["parent_version_id"] == "v0"


def test_pending_directive_set_and_pop(conn):
    insert_loop(conn, loop_id="L4", agent_id="solo_generic",
                mode="one_shot", budget_json="{}", continues_from_loop_id=None)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    set_pending_directive(
        conn, loop_id="L4", kind="await_rubric_approval",
        payload_json='{"diff": "..."}', expires_at=expires,
    )
    popped = pop_pending_directive(conn, loop_id="L4")
    assert popped is not None
    assert popped["kind"] == "await_rubric_approval"
    # After pop, the row is gone:
    assert pop_pending_directive(conn, loop_id="L4") is None
