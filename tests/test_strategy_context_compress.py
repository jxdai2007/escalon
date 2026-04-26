"""Tests for the context-compress strategy — DESIGN §5.7 + App C."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block
from escalon.config import SUMMARIZER_MODEL
from escalon.strategies.base import get
from escalon.strategies.context_compress import apply

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_agent(num_blocks: int = 3) -> AgentSpec:
    blocks = [
        Block(
            id=f"block_{i}",
            name=f"Block {i}",
            prompt=f"Prompt {i}",
            model="openrouter/anthropic/claude-sonnet-4-5",
        )
        for i in range(num_blocks)
    ]
    return AgentSpec(
        agent_id="test-agent",
        archetype="multi-agent",
        task_description="Solve the given coding problem correctly.",
        blocks=blocks,
    )


def _run(agent: AgentSpec, target: str) -> AgentSpec:
    import asyncio
    return asyncio.run(apply(agent, target, []))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_block_count_increases_by_one():
    """(a) Inserting the summarizer adds exactly one block."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    assert len(result.blocks) == len(agent.blocks) + 1


def test_summarizer_immediately_before_target():
    """(b) Summarizer is the block directly before the target."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    ids = [b.id for b in result.blocks]
    target_idx = ids.index("block_1")
    assert ids[target_idx - 1] == "summarize_before_block_1"


def test_meta_is_summarizer_true():
    """(c) meta.is_summarizer is True."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    summarizer = next(b for b in result.blocks if b.meta.get("is_summarizer"))
    assert summarizer.meta["is_summarizer"] is True


def test_meta_compression_ratio():
    """(d) meta.compression_ratio == 0.2."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    summarizer = next(b for b in result.blocks if b.meta.get("is_summarizer"))
    assert summarizer.meta["compression_ratio"] == pytest.approx(0.2)


def test_input_agent_unmutated():
    """(e) The original agent spec is not modified."""
    agent = _make_agent(3)
    original_ids = [b.id for b in agent.blocks]
    _run(agent, "block_1")
    assert [b.id for b in agent.blocks] == original_ids


def test_unknown_target_inserts_before_first_block():
    """(f) Unknown target → summarizer inserted before first block."""
    agent = _make_agent(3)
    result = _run(agent, "nonexistent_block")
    assert result.blocks[0].meta.get("is_summarizer") is True
    assert result.blocks[1].id == "block_0"


def test_whole_agent_target_inserts_before_first_block():
    """(f continued) whole_agent target → summarizer before first block."""
    agent = _make_agent(3)
    result = _run(agent, "whole_agent")
    assert result.blocks[0].meta.get("is_summarizer") is True
    assert result.blocks[1].id == "block_0"


def test_summarizer_uses_summarizer_model():
    """(g) Summarizer block uses SUMMARIZER_MODEL from config."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    summarizer = next(b for b in result.blocks if b.meta.get("is_summarizer"))
    assert summarizer.model == SUMMARIZER_MODEL


def test_summarizer_prompt_mentions_task_description():
    """(h) Summarizer prompt contains the agent's task_description."""
    agent = _make_agent(3)
    result = _run(agent, "block_1")
    summarizer = next(b for b in result.blocks if b.meta.get("is_summarizer"))
    assert agent.task_description in summarizer.prompt


def test_registered_as_context_compress():
    """(i) Strategy is registered under the canonical name 'context-compress'."""
    strategy = get("context-compress")
    assert strategy is apply
