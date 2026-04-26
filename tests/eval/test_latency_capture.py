"""Task 3 — LLMClient._last_call_meta carries latency_ms and reasoning_tokens."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from escalon.eval.client import LLMClient


@pytest.fixture()
def client():
    from escalon.loop.cost_meter import CostMeter

    return LLMClient(cost_meter=CostMeter())


@pytest.mark.asyncio
async def test_last_call_meta_populated(client):
    details = SimpleNamespace(reasoning_tokens=33)
    usage = SimpleNamespace(
        input_tokens=10,
        output_tokens=5,
        completion_tokens_details=details,
        thoughts_token_count=None,
    )
    mock_resp = SimpleNamespace(
        usage=usage,
        content=[SimpleNamespace(text="hello")],
    )
    mock_create = AsyncMock(return_value=mock_resp)
    # Patch the anthropic pool client
    mock_anth = MagicMock()
    mock_anth.messages.create = mock_create
    LLMClient._pool["anthropic"] = mock_anth

    await client.complete("anthropic/claude-3-5-haiku-20241022", [{"role": "user", "content": "hi"}])

    meta = client._last_call_meta
    assert meta["latency_ms"] >= 0
    assert meta["reasoning_tokens"] == 33
