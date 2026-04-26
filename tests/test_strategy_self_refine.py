"""Tests for the self-refine strategy (DESIGN §5.7 + App C)."""

from __future__ import annotations

import importlib
import importlib.util
import sys

import pytest

from escalon.agents.base import AgentSpec, Block, Trace

# Import self_refine directly to avoid __init__.py pulling in unimplemented siblings.
_spec = importlib.util.spec_from_file_location(
    "escalon.strategies.self_refine",
    __file__.replace("tests/test_strategy_self_refine.py", "src/escalon/strategies/self_refine.py"),
)
sr_module = importlib.util.module_from_spec(_spec)
sys.modules["escalon.strategies.self_refine"] = sr_module
_spec.loader.exec_module(sr_module)

from escalon.strategies.base import _REGISTRY  # noqa: E402


def _make_agent(block_ids: list[str] = None) -> AgentSpec:
    ids = block_ids or ["output"]
    blocks = [
        Block(id=bid, name=bid, prompt=f"You handle {bid}.", model="openrouter/anthropic/claude-sonnet-4-5")
        for bid in ids
    ]
    return AgentSpec(
        agent_id="test-agent",
        archetype="solo",
        task_description="Write a funny caption for a cartoon.",
        blocks=blocks,
    )


def _make_trace(final_output: str = "") -> Trace:
    return Trace(agent_id="test-agent", input={}, final_output=final_output)


# --- fixtures ---

@pytest.fixture()
def agent_single() -> AgentSpec:
    return _make_agent(["output"])


@pytest.fixture()
def agent_multi() -> AgentSpec:
    return _make_agent(["planner", "coder", "tester"])


@pytest.fixture()
def fake_llm(monkeypatch):
    """Monkeypatch LLMClient.complete to return a fixed reflection string."""
    async def _fake_complete(self, spec, messages, *, max_tokens=1024, temperature=0.0, system=None):
        return "Check that the output is on-topic and avoids repetition. Flag any hallucinated facts."

    from escalon.eval import client as client_mod
    monkeypatch.setattr(client_mod.LLMClient, "complete", _fake_complete)


@pytest.fixture()
def error_llm(monkeypatch):
    """Monkeypatch LLMClient.complete to raise an exception."""
    async def _raise(self, *args, **kwargs):
        raise RuntimeError("API error")

    from escalon.eval import client as client_mod
    monkeypatch.setattr(client_mod.LLMClient, "complete", _raise)


# --- tests ---

@pytest.mark.asyncio
async def test_max_iters_is_three(agent_single, fake_llm):
    """(a) meta.self_refine_max_iters must be 3."""
    result = await sr_module.apply(agent_single, "output", [])
    assert result.blocks[0].meta["self_refine_max_iters"] == 3


@pytest.mark.asyncio
async def test_reflection_prompt_non_empty(agent_single, fake_llm):
    """(b) meta.reflection_prompt must be a non-empty string."""
    result = await sr_module.apply(agent_single, "output", [])
    rp = result.blocks[0].meta["reflection_prompt"]
    assert isinstance(rp, str) and len(rp) > 0


@pytest.mark.asyncio
async def test_input_agent_not_mutated(agent_single, fake_llm):
    """(c) The input agent must not be mutated."""
    original_meta = dict(agent_single.blocks[0].meta)
    await sr_module.apply(agent_single, "output", [])
    assert agent_single.blocks[0].meta == original_meta


@pytest.mark.asyncio
async def test_unknown_target_uses_last_block(agent_multi, fake_llm):
    """(d) Unknown target → last block is modified."""
    result = await sr_module.apply(agent_multi, "nonexistent_block", [])
    # last block is "tester"
    tester = next(b for b in result.blocks if b.id == "tester")
    assert "self_refine_max_iters" in tester.meta
    # other blocks unchanged
    planner = next(b for b in result.blocks if b.id == "planner")
    assert "self_refine_max_iters" not in planner.meta


@pytest.mark.asyncio
async def test_llm_exception_uses_fallback(agent_single, error_llm):
    """(e) LLM exception → fallback reflection prompt used, valid agent returned."""
    result = await sr_module.apply(agent_single, "output", [])
    rp = result.blocks[0].meta["reflection_prompt"]
    assert rp == sr_module._FALLBACK_REFLECTION
    assert result.blocks[0].meta["self_refine_max_iters"] == 3


def test_registered_as_self_refine():
    """(f) Strategy is registered under 'self-refine'."""
    assert "self-refine" in _REGISTRY
    assert _REGISTRY["self-refine"] is sr_module.apply


@pytest.mark.asyncio
async def test_empty_failure_examples(agent_single, fake_llm):
    """(g) Empty failure_examples still produces a valid reflection prompt."""
    result = await sr_module.apply(agent_single, "output", [])
    rp = result.blocks[0].meta["reflection_prompt"]
    assert isinstance(rp, str) and len(rp) > 0
