"""ProposalLibrary CRUD tests (Task 7)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from escalon.loop.proposal_library import (
    ProposalLibrary,
    ProposalRecord,
)
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "test.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_register_and_list(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(
        name="verify_then_refine",
        description="critic + refine",
        plan=[
            {"strategy": "critic-insert", "target": "block_0", "hyperparams": {}},
            {"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"max_iters": 2}},
        ],
        source_urls=["https://arxiv.org/abs/2310.04408"],
        rationale="inspired by RECOMP",
    )
    records = lib.list()
    assert len(records) == 1
    r = records[0]
    assert r.name == "verify_then_refine"
    assert r.pick_count == 0
    assert r.win_count == 0
    assert len(r.plan) == 2
    assert r.plan[0]["strategy"] == "critic-insert"


def test_register_idempotent_on_name(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(name="x", description="v1", plan=[], source_urls=[], rationale="a")
    # Re-register same name with different content — keeps original (idempotent)
    lib.register(name="x", description="v2", plan=[], source_urls=[], rationale="b")
    records = lib.list()
    assert len(records) == 1
    assert records[0].description == "v1"  # original retained


def test_register_isolated_per_loop(conn):
    lib_a = ProposalLibrary(conn=conn, loop_id="loop_a")
    lib_b = ProposalLibrary(conn=conn, loop_id="loop_b")
    lib_a.register(name="x", description="a", plan=[], source_urls=[], rationale="r")
    assert len(lib_a.list()) == 1
    assert len(lib_b.list()) == 0


def test_bump_pick_and_win(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(name="x", description="d", plan=[], source_urls=[], rationale="r")
    lib.bump_pick("x")
    lib.bump_pick("x")
    lib.bump_win("x")
    rec = lib.list()[0]
    assert rec.pick_count == 2
    assert rec.win_count == 1


def test_bump_unknown_name_raises(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    with pytest.raises(KeyError):
        lib.bump_pick("does-not-exist")
