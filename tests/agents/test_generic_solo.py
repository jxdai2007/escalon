"""Tests for the generic solo single-block runner + spec encode/decode."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from escalon.agents.base import AgentSpec, Block, get_runner
from escalon.agents.generic_solo import (
    GENERIC_SOLO_AGENT_ID,
    build_generic_solo_spec,
    spec_from_dict,
    spec_to_dict,
)


def test_build_generic_solo_spec_minimal():
    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="You are a haiku poet.",
    )
    assert spec.agent_id == "solo_generic"
    assert spec.archetype == "solo"
    assert spec.task_description == "write haikus"
    assert len(spec.blocks) == 1
    assert spec.blocks[0].id == "block0"
    assert spec.blocks[0].name == "generator"
    assert spec.blocks[0].prompt == "You are a haiku poet."
    assert spec.meta.get("style_examples") is None  # not provided


def test_build_generic_solo_spec_with_style_examples():
    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="You are a haiku poet.",
        style_examples=["snow / settles / silently", "rain / on glass / softly"],
        max_tokens=120,
        temperature=0.8,
    )
    assert spec.meta["style_examples"] == [
        "snow / settles / silently", "rain / on glass / softly",
    ]
    assert spec.blocks[0].max_tokens == 120
    assert spec.blocks[0].temperature == 0.8


def test_spec_round_trip():
    spec = build_generic_solo_spec(
        task_description="t",
        block_prompt="p",
        style_examples=["a", "b"],
    )
    encoded = spec_to_dict(spec)
    decoded = spec_from_dict(encoded)
    assert decoded.agent_id == spec.agent_id
    assert decoded.archetype == spec.archetype
    assert decoded.task_description == spec.task_description
    assert decoded.meta == spec.meta
    assert len(decoded.blocks) == 1
    assert decoded.blocks[0].prompt == spec.blocks[0].prompt


def test_runner_registered():
    """Importing the module registers the runner under the agent_id."""
    runner = get_runner(GENERIC_SOLO_AGENT_ID)
    assert runner is not None


@pytest.mark.asyncio
async def test_run_generic_solo_executes_block_with_input():
    """End-to-end: runner uses LLMClient to call execute_block on input_row['input']."""
    from escalon.agents.generic_solo import run_generic_solo

    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="haiku poet",
    )
    fake_result = MagicMock()
    fake_result.output = "snow falls\nquietly\non still leaves"
    fake_result.samples = []
    fake_result.iterations = []

    with patch("escalon.agents.generic_solo.execute_block",
               new=AsyncMock(return_value=fake_result)):
        trace = await run_generic_solo(spec, {"input": "write a haiku about snow"})

    assert trace.agent_id == "solo_generic"
    assert trace.final_output == "snow falls\nquietly\non still leaves"
    assert len(trace.steps) == 1
    assert trace.steps[0].block_id == "block0"


@pytest.mark.asyncio
async def test_run_generic_solo_prepends_style_examples():
    """When spec has style_examples in meta, they appear in the user-content prefix."""
    from escalon.agents.generic_solo import run_generic_solo

    spec = build_generic_solo_spec(
        task_description="write haikus",
        block_prompt="haiku poet",
        style_examples=["snow / settles / silently"],
    )
    captured = {}

    async def _fake_execute_block(block, user_content, **kw):
        captured["user_content"] = user_content
        result = MagicMock()
        result.output = "x"
        result.samples = []
        result.iterations = []
        return result

    with patch("escalon.agents.generic_solo.execute_block",
               new=_fake_execute_block):
        await run_generic_solo(spec, {"input": "topic: rain"})

    assert "EXAMPLES YOU LIKE" in captured["user_content"]
    assert "snow / settles / silently" in captured["user_content"]
    assert "topic: rain" in captured["user_content"]
