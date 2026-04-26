"""Tests for the self-consistency strategy (DESIGN §5.7 + App C)."""

from __future__ import annotations

import asyncio

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.strategies import base as strategy_base
from escalon.strategies.self_consistency import apply

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_block(block_id: str, name: str | None = None) -> Block:
    return Block(
        id=block_id,
        name=name or block_id,
        prompt=f"You are {block_id}.",
        model="openrouter/anthropic/claude-sonnet-4-5",
    )


def _make_agent(
    blocks: list[Block] | None = None,
    rubric_key: str = "",
    agent_id: str = "test-agent",
) -> AgentSpec:
    return AgentSpec(
        agent_id=agent_id,
        archetype="solo",
        task_description="test task",
        blocks=blocks or [_make_block("main")],
        meta={"rubric_key": rubric_key} if rubric_key else {},
    )


def run(coro):
    # asyncio.run() creates + closes its own loop per call, so it works regardless of
    # what other tests did to the event loop. asyncio.get_event_loop() does not.
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# (a) Target block gets self_consistency_n == 3
# ---------------------------------------------------------------------------

def test_target_block_gets_n_equals_3():
    agent = _make_agent(blocks=[_make_block("coder"), _make_block("tester")])
    result = run(apply(agent, "coder", []))
    coder = next(b for b in result.blocks if b.id == "coder")
    assert coder.meta["self_consistency_n"] == 3


# ---------------------------------------------------------------------------
# (b) Other blocks are untouched
# ---------------------------------------------------------------------------

def test_other_blocks_untouched():
    agent = _make_agent(blocks=[_make_block("coder"), _make_block("tester")])
    result = run(apply(agent, "coder", []))
    tester = next(b for b in result.blocks if b.id == "tester")
    assert "self_consistency_n" not in tester.meta
    assert "aggregator" not in tester.meta
    assert "temperature_override" not in tester.meta


# ---------------------------------------------------------------------------
# (c) Original agent is not mutated
# ---------------------------------------------------------------------------

def test_original_agent_unmutated():
    block = _make_block("main")
    agent = _make_agent(blocks=[block])
    original_meta = dict(block.meta)
    run(apply(agent, "main", []))
    assert block.meta == original_meta          # block object itself unchanged
    assert agent.blocks[0].meta == original_meta  # agent's list entry unchanged


# ---------------------------------------------------------------------------
# (d) Aggregator: exact_match for coder/rag, llm_vote for humor/default
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rubric_key", ["coder", "rag"])
def test_aggregator_exact_match_for_verifiable(rubric_key):
    agent = _make_agent(rubric_key=rubric_key)
    result = run(apply(agent, "main", []))
    assert result.blocks[0].meta["aggregator"] == "exact_match"


@pytest.mark.parametrize("rubric_key", ["humor", "", "creative", "unknown"])
def test_aggregator_llm_vote_for_non_verifiable(rubric_key):
    agent = _make_agent(rubric_key=rubric_key)
    result = run(apply(agent, "main", []))
    assert result.blocks[0].meta["aggregator"] == "llm_vote"


# ---------------------------------------------------------------------------
# (e) Unknown target → first block gets the meta
# ---------------------------------------------------------------------------

def test_unknown_target_falls_back_to_first_block():
    agent = _make_agent(blocks=[_make_block("alpha"), _make_block("beta")])
    result = run(apply(agent, "nonexistent-block", []))
    alpha = next(b for b in result.blocks if b.id == "alpha")
    beta = next(b for b in result.blocks if b.id == "beta")
    assert alpha.meta.get("self_consistency_n") == 3
    assert "self_consistency_n" not in beta.meta


def test_whole_agent_target_falls_back_to_first_block():
    agent = _make_agent(blocks=[_make_block("planner"), _make_block("coder")])
    result = run(apply(agent, "whole_agent", []))
    planner = next(b for b in result.blocks if b.id == "planner")
    coder = next(b for b in result.blocks if b.id == "coder")
    assert planner.meta.get("self_consistency_n") == 3
    assert "self_consistency_n" not in coder.meta


# ---------------------------------------------------------------------------
# (f) Registered as "self-consistency"
# ---------------------------------------------------------------------------

def test_registered_as_self_consistency():
    assert "self-consistency" in strategy_base.all_names()
    assert strategy_base.get("self-consistency") is apply


# ---------------------------------------------------------------------------
# (g) temperature_override is present
# ---------------------------------------------------------------------------

def test_temperature_override_present():
    agent = _make_agent()
    result = run(apply(agent, "main", []))
    assert "temperature_override" in result.blocks[0].meta
    assert result.blocks[0].meta["temperature_override"] == 0.8


# ---------------------------------------------------------------------------
# Extra: failure_examples arg is accepted (no LLM calls — pure config)
# ---------------------------------------------------------------------------

def test_accepts_nonempty_failure_examples():
    agent = _make_agent()
    trace = Trace(agent_id="test-agent", input={"q": "?"}, final_output="bad")
    result = run(apply(agent, "main", [trace]))
    assert result.blocks[0].meta["self_consistency_n"] == 3


# ---------------------------------------------------------------------------
# Extra: meta merges with existing block meta (does not wipe keys)
# ---------------------------------------------------------------------------

def test_meta_merges_with_existing_block_meta():
    block = Block(
        id="main",
        name="main",
        prompt="p",
        model="m",
        meta={"existing_flag": True},
    )
    agent = _make_agent(blocks=[block])
    result = run(apply(agent, "main", []))
    assert result.blocks[0].meta["existing_flag"] is True
    assert result.blocks[0].meta["self_consistency_n"] == 3
