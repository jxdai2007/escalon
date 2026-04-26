"""Tests for escalon.introspect.introspector — covers DESIGN §5.1 heuristics.

Uses asyncio_mode="auto" (see pyproject.toml), so async test functions are
awaited by pytest-asyncio automatically — no @pytest.mark.asyncio needed.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

from escalon.agents.base import AgentSpec, Block, Trace, TraceStep
from escalon.agents.humor_captioner import build_spec as humor_spec
from escalon.agents.multi_agent_coder import build_spec as coder_spec
from escalon.agents.react_rag import build_spec as rag_spec
from escalon.introspect.introspector import classify_via_llm, introspect

# ---------------------------------------------------------------------------
# (a) humor spec → solo
# ---------------------------------------------------------------------------


async def test_humor_archetype_is_solo() -> None:
    profile = await introspect(humor_spec())
    assert profile.archetype == "solo"
    assert profile.num_blocks == 1
    assert profile.num_tools == 0


# ---------------------------------------------------------------------------
# (b) coder spec → multi-agent
# ---------------------------------------------------------------------------


async def test_coder_archetype_is_multi_agent() -> None:
    profile = await introspect(coder_spec())
    assert profile.archetype == "multi-agent"
    assert profile.num_blocks == 3


# ---------------------------------------------------------------------------
# (c) rag spec → rag-heavy
# ---------------------------------------------------------------------------


async def test_rag_archetype_is_rag_heavy() -> None:
    profile = await introspect(rag_spec())
    assert profile.archetype == "rag-heavy"
    assert profile.uses_retrieval is True
    assert profile.num_tools == 2


# ---------------------------------------------------------------------------
# (d) custom spec with only tools=["calculator"] → tool-heavy
# ---------------------------------------------------------------------------


async def test_custom_tool_only_is_tool_heavy() -> None:
    spec = AgentSpec(
        agent_id="calculator_agent",
        archetype="tool-heavy",
        task_description="Perform arithmetic calculations.",
        blocks=[
            Block(
                id="calc",
                name="calc",
                prompt="You are a calculator.",
                model="openrouter/anthropic/claude-sonnet-4-5",
            )
        ],
        tools=["calculator"],
    )
    profile = await introspect(spec)
    assert profile.archetype == "tool-heavy"
    assert profile.uses_retrieval is False


# ---------------------------------------------------------------------------
# (e) trace provided → avg_turns matches step count
# ---------------------------------------------------------------------------


async def test_trace_provided_avg_turns() -> None:
    spec = humor_spec()  # 1 block, but we provide a 5-step trace
    trace = Trace(
        agent_id="humor",
        input={"question": "test"},
        steps=[
            TraceStep(
                block_id="captioner",
                block_name="captioner",
                input_summary="scene",
                output=f"caption {i}",
                tokens_in=10,
                tokens_out=5,
            )
            for i in range(5)
        ],
    )
    profile = await introspect(spec, example_trace=trace)
    assert profile.avg_turns == 5
    assert profile.avg_tokens_per_run == 5 * (10 + 5)  # 75


# ---------------------------------------------------------------------------
# (f) no trace → avg_turns == num_blocks
# ---------------------------------------------------------------------------


async def test_no_trace_avg_turns_equals_num_blocks() -> None:
    spec = coder_spec()
    profile = await introspect(spec, example_trace=None)
    assert profile.avg_turns == profile.num_blocks == 3
    assert profile.avg_tokens_per_run == 0


# ---------------------------------------------------------------------------
# (g) classify_via_llm exists, is callable, monkeypatched LLM
# ---------------------------------------------------------------------------


async def test_classify_via_llm_is_callable_with_mock() -> None:
    """classify_via_llm must exist, accept a fake client, and return a valid archetype."""
    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value="solo")

    spec = humor_spec()
    result = await classify_via_llm(spec, client=mock_client)

    assert result == "solo"
    mock_client.complete.assert_called_once()


async def test_classify_via_llm_falls_back_on_garbage_response() -> None:
    """If LLM returns junk, classify_via_llm should fall back to heuristic."""
    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value="GARBAGE_NOT_AN_ARCHETYPE")

    spec = humor_spec()
    result = await classify_via_llm(spec, client=mock_client)

    # heuristic: 1 block, 0 tools → "solo"
    assert result == "solo"
