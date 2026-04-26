"""LLMClient.complete_with_tools() shape test (Task 8)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from escalon.eval.client import LLMClient, ToolCall, ToolCallResult


@pytest.mark.asyncio
async def test_complete_with_tools_returns_text_when_no_tool_call():
    """When the model emits text instead of a tool call, content is returned."""
    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock()]
    fake_resp.choices[0].message.content = "Hello"
    fake_resp.choices[0].message.tool_calls = None
    fake_resp.usage = MagicMock(prompt_tokens=10, completion_tokens=5)
    fake_resp.usage.completion_tokens_details = None

    client = LLMClient()
    with patch.object(client, "_raw_call", AsyncMock(return_value=fake_resp)):
        result = await client.complete_with_tools(
            "openrouter/openai/gpt-5.5",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
        )
    assert isinstance(result, ToolCallResult)
    assert result.content == "Hello"
    assert result.tool_calls == []


@pytest.mark.asyncio
async def test_complete_with_tools_returns_tool_calls():
    """When the model emits tool_calls, they are parsed into ToolCall objects."""
    tc_msg = MagicMock()
    tc_msg.id = "call_1"
    tc_msg.function.name = "web_search"
    tc_msg.function.arguments = '{"query": "self-refine humor"}'
    tc_msg.type = "function"

    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock()]
    fake_resp.choices[0].message.content = None
    fake_resp.choices[0].message.tool_calls = [tc_msg]
    fake_resp.usage = MagicMock(prompt_tokens=10, completion_tokens=20)
    fake_resp.usage.completion_tokens_details = None

    client = LLMClient()
    with patch.object(client, "_raw_call", AsyncMock(return_value=fake_resp)):
        result = await client.complete_with_tools(
            "openrouter/openai/gpt-5.5",
            messages=[{"role": "user", "content": "find papers"}],
            tools=[{"type": "function", "function": {
                "name": "web_search", "description": "search",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}
            }}],
        )
    assert result.content is None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].id == "call_1"
    assert result.tool_calls[0].name == "web_search"
    assert result.tool_calls[0].arguments == {"query": "self-refine humor"}


@pytest.mark.asyncio
async def test_complete_with_tools_passes_kwargs_to_openai_create():
    """Production-gap regression: tools/tool_choice must reach client.chat.completions.create.

    Unlike the other tests this does NOT mock _raw_call — it mocks the OpenAI client
    returned by LLMClient._openai_client so the full call path is exercised and we can
    assert that tools + tool_choice arrive in the actual HTTP call kwargs.
    """
    # Build a fake chat.completions.create that returns a minimal tool-call response.
    tc_msg = MagicMock()
    tc_msg.id = "call_prod"
    tc_msg.function.name = "lookup"
    tc_msg.function.arguments = '{"id": 42}'
    tc_msg.type = "function"

    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock()]
    fake_resp.choices[0].message.content = None
    fake_resp.choices[0].message.tool_calls = [tc_msg]
    fake_resp.usage = MagicMock(prompt_tokens=8, completion_tokens=12)
    fake_resp.usage.completion_tokens_details = None

    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(return_value=fake_resp)

    tool_def = {"type": "function", "function": {
        "name": "lookup", "description": "look up an id",
        "parameters": {"type": "object", "properties": {"id": {"type": "integer"}}},
    }}

    client = LLMClient()
    with patch.object(LLMClient, "_openai_client", return_value=mock_openai):
        result = await client.complete_with_tools(
            "openai/gpt-4o-mini",
            messages=[{"role": "user", "content": "look up 42"}],
            tools=[tool_def],
            tool_choice="auto",
        )

    # Verify the production path: tools + tool_choice reached the HTTP layer.
    call_kwargs = mock_openai.chat.completions.create.call_args
    assert call_kwargs is not None, "create() was never called"
    kwargs = call_kwargs.kwargs if call_kwargs.kwargs else call_kwargs[1]
    assert "tools" in kwargs, "tools kwarg missing from create() — production gap!"
    assert kwargs["tools"] == [tool_def]
    assert "tool_choice" in kwargs, "tool_choice kwarg missing from create()"
    assert kwargs["tool_choice"] == "auto"

    # Sanity-check the parsed result.
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "lookup"
    assert result.tool_calls[0].arguments == {"id": 42}
