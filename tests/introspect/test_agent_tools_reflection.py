"""Reflection-tool dispatch (Task 10)."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.introspect.agent_tools import build_tool_registry, dispatch_tool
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


@pytest.mark.asyncio
async def test_read_proposal_library_empty(conn):
    reg = build_tool_registry(env={})
    assert "read_proposal_library" in reg.tool_definitions_by_name()
    result = await dispatch_tool(
        registry=reg,
        name="read_proposal_library",
        arguments={},
        context={"loop_id": "loop1", "conn": conn, "emit": lambda *a, **k: None,
                 "iter_n": 1, "step": 1},
    )
    assert result == {"proposals": []}


@pytest.mark.asyncio
async def test_read_proposal_library_with_records(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(
        name="vtr", description="verify then refine",
        plan=[{"strategy": "self-refine", "target": "block_0", "hyperparams": {}}],
        source_urls=[], rationale="r",
    )
    lib.bump_pick("vtr")

    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="read_proposal_library", arguments={},
        context={"loop_id": "loop1", "conn": conn, "emit": lambda *a, **k: None,
                 "iter_n": 1, "step": 1},
    )
    assert len(result["proposals"]) == 1
    assert result["proposals"][0]["name"] == "vtr"
    assert result["proposals"][0]["pick_count"] == 1
