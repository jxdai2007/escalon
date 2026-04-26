"""Task 9 — OpenRouterExecutor.run_with_metrics returns ExecResult."""

import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from escalon.bakeoff.runner import ExecResult, OpenRouterExecutor
from escalon.eval.openrouter_client import ChatResult


@pytest.fixture()
def mock_client():
    client = MagicMock()
    client.chat = AsyncMock(return_value=ChatResult(
        content="hello world",
        tokens_in=20,
        tokens_out=10,
        model="openai/gpt-4.1-mini",
        cost_usd=0.0,
    ))
    return client


@pytest.mark.asyncio
async def test_run_with_metrics_returns_exec_result(mock_client):
    executor = OpenRouterExecutor(client=mock_client)
    result = await executor.run_with_metrics("openai/gpt-4.1-mini", "Say hello")
    assert isinstance(result, ExecResult)
    assert result.content == "hello world"
    assert result.tokens_in == 20
    assert result.tokens_out == 10
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_run_delegates_to_run_with_metrics(mock_client):
    executor = OpenRouterExecutor(client=mock_client)
    output = await executor.run("openai/gpt-4.1-mini", "Say hello")
    assert output == "hello world"


@pytest.mark.asyncio
async def test_run_with_metrics_reasoning_tokens_zero_by_default(mock_client):
    executor = OpenRouterExecutor(client=mock_client)
    result = await executor.run_with_metrics("openai/gpt-4.1-mini", "test")
    assert result.reasoning_tokens == 0
