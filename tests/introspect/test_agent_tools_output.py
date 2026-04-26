"""Output-tool validation + dispatch (Task 11)."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.introspect.agent_tools import (
    build_tool_registry,
    dispatch_tool,
    validate_composed_plan,
)
from escalon.loop.proposal_library import ProposalLibrary
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_validate_plan_accepts_known_atomics():
    plan = [
        {"strategy": "self-consistency", "target": "block_0",
         "hyperparams": {"self_consistency_n": 5, "aggregator": "majority"}},
        {"strategy": "critic-insert", "target": "block_0",
         "hyperparams": {"critic_prompt": "rate it"}},
    ]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert ok, f"plan should validate: {err}"


def test_validate_plan_rejects_unknown_strategy():
    plan = [{"strategy": "decomposer", "target": "block_0", "hyperparams": {}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "decomposer" in err.lower()


def test_validate_plan_rejects_unknown_target():
    plan = [{"strategy": "self-refine", "target": "nope_block", "hyperparams": {}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "target" in err.lower()


def test_validate_plan_rejects_unknown_hyperparam():
    plan = [{"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"beam_search_width": 4}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "beam_search_width" in err


def test_validate_plan_rejects_oversized_hyperparam():
    plan = [{"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"max_iters": 999}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok


@pytest.mark.asyncio
async def test_propose_composition_registers_in_library(conn):
    reg = build_tool_registry(env={})
    emitted = []
    result = await dispatch_tool(
        registry=reg, name="propose_composition",
        arguments={
            "name": "vtr",
            "description": "verify then refine",
            "plan": [
                {"strategy": "critic-insert", "target": "block_0", "hyperparams": {}},
                {"strategy": "self-refine", "target": "block_0",
                 "hyperparams": {"max_iters": 2}},
            ],
            "source_urls": ["https://arxiv.org/abs/x"],
            "rationale": "smoke test",
        },
        context={
            "loop_id": "loop1", "conn": conn,
            "valid_block_ids": ["block_0"],
            "emit": lambda kind, data: emitted.append((kind, data)),
            "iter_n": 1, "step": 1,
        },
    )
    assert result.get("registered") is True
    # Library has it
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    assert len(lib.list()) == 1
    # Event was emitted
    assert any(k == "strategy_proposed" for k, _ in emitted)


@pytest.mark.asyncio
async def test_propose_composition_rejects_invalid_plan(conn):
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="propose_composition",
        arguments={
            "name": "bad",
            "description": "x",
            "plan": [{"strategy": "decomposer", "target": "block_0", "hyperparams": {}}],
            "source_urls": [], "rationale": "r",
        },
        context={
            "loop_id": "loop1", "conn": conn, "valid_block_ids": ["block_0"],
            "emit": lambda *a, **k: None, "iter_n": 1, "step": 1,
        },
    )
    assert "error" in result
    # Library is empty
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    assert lib.list() == []


@pytest.mark.asyncio
async def test_final_picks_validates_composed_inline(conn):
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="final_picks",
        arguments={
            "picks": [
                {"kind": "atomic", "strategy": "self-consistency",
                 "target": "block_0", "rationale": "r",
                 "hyperparams": {"self_consistency_n": 3}},
                {"kind": "composed", "name": "vtr",
                 "plan": [
                    {"strategy": "self-refine", "target": "block_0",
                     "hyperparams": {"max_iters": 2}},
                 ],
                 "rationale": "r"},
            ],
            "research_trace": {"queries_run": [], "papers_read": [],
                                "library_proposals_consulted": [],
                                "synthesis_reasoning": "x"},
        },
        context={
            "loop_id": "loop1", "conn": conn, "valid_block_ids": ["block_0"],
            "emit": lambda *a, **k: None, "iter_n": 1, "step": 5,
        },
    )
    assert result.get("terminating") is True
    assert len(result["picks"]) == 2
