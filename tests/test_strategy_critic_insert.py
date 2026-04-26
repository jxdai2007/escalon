"""Tests for the critic-insert strategy (DESIGN §5.7 + App C)."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.eval.client import LLMClient
from escalon.strategies import critic_insert
from escalon.strategies.base import get


def _mk_agent(num_blocks: int = 3) -> AgentSpec:
    blocks = [
        Block(id=f"blk_{i}", name=f"blk_{i}", prompt=f"P{i}", model="m")
        for i in range(num_blocks)
    ]
    return AgentSpec(
        agent_id="test_agent",
        archetype="multi-agent",
        task_description="Produce correct output.",
        blocks=blocks,
    )


def _mk_traces(outputs: list[str]) -> list[Trace]:
    return [
        Trace(agent_id="test_agent", input={}, final_output=o)
        for o in outputs
    ]


@pytest.fixture
def fake_llm(monkeypatch):
    async def _complete(self, *args, **kwargs):
        return "FAKE GENERATED CRITIC PROMPT"
    monkeypatch.setattr(LLMClient, "complete", _complete)


@pytest.fixture
def failing_llm(monkeypatch):
    async def _boom(self, *args, **kwargs):
        raise RuntimeError("llm down")
    monkeypatch.setattr(LLMClient, "complete", _boom)


async def test_block_count_increases_by_one(fake_llm) -> None:
    agent = _mk_agent(3)
    out = await critic_insert.apply(agent, "blk_1", [])
    assert len(out.blocks) == 4


async def test_critic_inserted_immediately_after_target(fake_llm) -> None:
    agent = _mk_agent(3)
    out = await critic_insert.apply(agent, "blk_1", [])
    ids = [b.id for b in out.blocks]
    target_idx = ids.index("blk_1")
    assert ids[target_idx + 1] == "critic_of_blk_1"


async def test_critic_meta_is_critic_true(fake_llm) -> None:
    agent = _mk_agent(3)
    out = await critic_insert.apply(agent, "blk_0", [])
    critic = next(b for b in out.blocks if b.meta.get("is_critic"))
    assert critic.meta["is_critic"] is True
    assert critic.meta["critiques_block_id"] == "blk_0"
    assert critic.meta["behavior"] == "revise_if_flagged"


async def test_input_agent_unmutated(fake_llm) -> None:
    agent = _mk_agent(3)
    original_ids = [b.id for b in agent.blocks]
    out = await critic_insert.apply(agent, "blk_0", [])
    assert len(agent.blocks) == 3
    assert [b.id for b in agent.blocks] == original_ids
    assert out.blocks is not agent.blocks


async def test_unknown_target_uses_last_block(fake_llm) -> None:
    agent = _mk_agent(3)
    out = await critic_insert.apply(agent, "nonexistent_block", [])
    ids = [b.id for b in out.blocks]
    last_original_id = "blk_2"
    last_idx = ids.index(last_original_id)
    assert ids[last_idx + 1] == f"critic_of_{last_original_id}"


async def test_whole_agent_target_uses_last_block(fake_llm) -> None:
    agent = _mk_agent(2)
    out = await critic_insert.apply(agent, "whole_agent", [])
    ids = [b.id for b in out.blocks]
    assert ids[-1] == "critic_of_blk_1"


async def test_llm_exception_fallback_critic_inserted(failing_llm) -> None:
    agent = _mk_agent(2)
    out = await critic_insert.apply(agent, "blk_0", [])
    assert len(out.blocks) == 3
    critic = next(b for b in out.blocks if b.meta.get("is_critic"))
    assert "You are a critic" in critic.prompt


async def test_registered_as_critic_insert() -> None:
    fn = get("critic-insert")
    assert fn is critic_insert.apply


async def test_failure_excerpts_included_in_llm_call(monkeypatch) -> None:
    captured: list[dict] = []

    async def _capture(self, spec, messages, **kwargs):
        captured.append({"messages": messages, "kwargs": kwargs})
        return "PROMPT"

    monkeypatch.setattr(LLMClient, "complete", _capture)
    agent = _mk_agent(2)
    traces = _mk_traces(["bad output A", "bad output B"])
    await critic_insert.apply(agent, "blk_0", traces)
    assert len(captured) == 1
    content = captured[0]["messages"][0]["content"]
    assert "bad output A" in content
    assert "bad output B" in content
