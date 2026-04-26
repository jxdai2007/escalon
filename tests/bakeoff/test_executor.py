import pytest
from unittest.mock import AsyncMock
from escalon.bakeoff.runner import OpenRouterExecutor
from escalon.eval.openrouter_client import ChatResult


@pytest.mark.asyncio
async def test_executor_returns_chat_content():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content="model output", tokens_in=10, tokens_out=20, model="x",
    ))
    executor = OpenRouterExecutor(client=fake_client)
    out = await executor.run(model="anthropic/claude-haiku-4.5", prompt="hi")
    assert out == "model output"
    fake_client.chat.assert_called_once()
