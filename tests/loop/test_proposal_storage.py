"""Tests for strategy_proposals storage helpers — P9 Task 8."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.loop.storage import (
    init_schema,
    insert_loop,
    insert_strategy_proposal,
    load_strategy_proposals,
    update_strategy_proposal_status,
)


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "loops.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    insert_loop(c, loop_id="L1", agent_id="t", mode="one_shot",
                budget_json='{"max_iterations": 1}', continues_from_loop_id=None)
    yield c
    c.close()


def test_insert_and_load_proposal(conn):
    insert_strategy_proposal(
        conn, proposal_id="P1", loop_id="L1",
        name="anchor_calibration", description="d",
        authority_score=0.82, estimated_effort="atomic",
        pseudocode="x = anchor(...)", source_urls=["https://x.test/a"],
    )
    rows = load_strategy_proposals(conn, loop_id="L1")
    assert len(rows) == 1
    r = rows[0]
    assert r["id"] == "P1"
    assert r["name"] == "anchor_calibration"
    assert r["authority_score"] == pytest.approx(0.82)
    assert r["source_urls"] == ["https://x.test/a"]
    assert r["status"] == "pending"


def test_filter_by_status(conn):
    insert_strategy_proposal(
        conn, proposal_id="P1", loop_id="L1", name="a", description="d",
        authority_score=0.5, estimated_effort="atomic", pseudocode="x",
        source_urls=[], status="pending",
    )
    insert_strategy_proposal(
        conn, proposal_id="P2", loop_id="L1", name="b", description="d",
        authority_score=0.6, estimated_effort="composed", pseudocode="x",
        source_urls=[], status="auto_injected",
    )
    pend = load_strategy_proposals(conn, loop_id="L1", status="pending")
    auto = load_strategy_proposals(conn, loop_id="L1", status="auto_injected")
    assert len(pend) == 1 and pend[0]["id"] == "P1"
    assert len(auto) == 1 and auto[0]["id"] == "P2"


def test_update_status(conn):
    insert_strategy_proposal(
        conn, proposal_id="P1", loop_id="L1", name="a", description="d",
        authority_score=0.5, estimated_effort="atomic", pseudocode="x",
        source_urls=[],
    )
    assert update_strategy_proposal_status(conn, proposal_id="P1", status="user_approved") is True
    rows = load_strategy_proposals(conn, loop_id="L1")
    assert rows[0]["status"] == "user_approved"


def test_update_status_unknown_returns_false(conn):
    assert update_strategy_proposal_status(conn, proposal_id="missing", status="x") is False


def test_idempotent_init_schema(tmp_path):
    """init_schema runs twice without error — verifies migration idempotency."""
    db = tmp_path / "loops.db"
    c = sqlite3.connect(db, isolation_level=None)
    init_schema(c)
    init_schema(c)  # second time should not raise
    insert_loop(c, loop_id="L2", agent_id="t", mode="one_shot",
                budget_json='{}', continues_from_loop_id=None)
    insert_strategy_proposal(
        c, proposal_id="P1", loop_id="L2", name="a", description="d",
        authority_score=0.5, estimated_effort="atomic", pseudocode="x",
        source_urls=[],
    )
    c.close()
