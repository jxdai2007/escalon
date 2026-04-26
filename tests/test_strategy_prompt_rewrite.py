"""Tests for prompt-rewrite strategy. DESIGN §5.7 + App C."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from escalon.agents.base import AgentSpec, Block, Trace, TraceStep
from escalon.strategies import base as strategy_base


def _mk_spec() -> AgentSpec:
    return AgentSpec(
        agent_id="test",
        archetype="multi-agent",
        task_description="Write a haiku about clouds.",
        blocks=[
            Block(id="drafter", name="drafter", prompt="Draft a haiku.", model="m"),
            Block(id="refiner", name="refiner", prompt="Refine the haiku.", model="m"),
        ],
    )


def _mk_trace(block_id: str = "drafter", block_output: str = "bad output") -> Trace:
    return Trace(
        agent_id="test",
        input={"q": "clouds"},
        steps=[TraceStep(
            block_id=block_id,
            block_name=block_id,
            input_summary="...",
            output=block_output,
        )],
        final_output="bad final",
        score=0.2,
    )


def _patch_llm(monkeypatch: pytest.MonkeyPatch, return_value: str = "IMPROVED PROMPT") -> None:
    """Replace LLMClient.complete with an AsyncMock that returns return_value."""
    mock_client = MagicMock()
    mock_client.return_value.complete = AsyncMock(return_value=return_value)

    import escalon.strategies.prompt_rewrite as mod
    monkeypatch.setattr(mod, "LLMClient", mock_client)


async def test_returns_new_spec_with_updated_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_llm(monkeypatch, "BETTER SYSTEM PROMPT")
    import escalon.strategies.prompt_rewrite as mod
    agent = _mk_spec()
    result = await mod.apply(agent, "drafter", [_mk_trace()])
    drafter = next(b for b in result.blocks if b.id == "drafter")
    assert drafter.prompt == "BETTER SYSTEM PROMPT"


async def test_input_spec_not_mutated(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_llm(monkeypatch, "NEW PROMPT")
    import escalon.strategies.prompt_rewrite as mod
    agent = _mk_spec()
    original_prompt = agent.blocks[0].prompt
    await mod.apply(agent, "drafter", [_mk_trace()])
    assert agent.blocks[0].prompt == original_prompt


async def test_unknown_target_falls_back_to_first_block(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_llm(monkeypatch, "FIRST BLOCK REWRITE")
    import escalon.strategies.prompt_rewrite as mod
    agent = _mk_spec()
    result = await mod.apply(agent, "nonexistent-block", [_mk_trace()])
    first_block = result.blocks[0]
    assert first_block.prompt == "FIRST BLOCK REWRITE"
    # Ensure the second block is untouched.
    refiner = next(b for b in result.blocks if b.id == "refiner")
    assert refiner.prompt == "Refine the haiku."


async def test_empty_failure_examples_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_llm(monkeypatch, "PROMPT WITH NO EXAMPLES")
    import escalon.strategies.prompt_rewrite as mod
    agent = _mk_spec()
    result = await mod.apply(agent, "drafter", [])
    drafter = next(b for b in result.blocks if b.id == "drafter")
    assert drafter.prompt == "PROMPT WITH NO EXAMPLES"


async def test_registered_in_strategy_registry() -> None:
    # Importing the module triggers @register side effect.
    import escalon.strategies.prompt_rewrite  # noqa: F401
    fn = strategy_base.get("prompt-rewrite")
    import escalon.strategies.prompt_rewrite as mod
    assert fn is mod.apply


async def test_llm_exception_returns_original_agent_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_client = MagicMock()
    mock_client.return_value.complete = AsyncMock(side_effect=RuntimeError("network down"))
    import escalon.strategies.prompt_rewrite as mod
    monkeypatch.setattr(mod, "LLMClient", mock_client)

    agent = _mk_spec()
    result = await mod.apply(agent, "drafter", [_mk_trace()])
    # Must return the exact same object on LLM failure.
    assert result is agent


async def test_fence_stripping_applied_to_llm_output(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_with_fences = "```python\nSYSTEM PROMPT BODY\n```"
    _patch_llm(monkeypatch, raw_with_fences)
    import escalon.strategies.prompt_rewrite as mod
    agent = _mk_spec()
    result = await mod.apply(agent, "drafter", [_mk_trace()])
    drafter = next(b for b in result.blocks if b.id == "drafter")
    assert drafter.prompt == "SYSTEM PROMPT BODY"
    assert "```" not in drafter.prompt
