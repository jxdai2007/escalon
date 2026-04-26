"""Tests for LLMClient extensions — concurrency + retry + cost. Spec §2, §6."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from escalon.eval.client import LLMClient
from escalon.loop.cost_meter import CostMeter


def _stub_resp(tokens_in=100, tokens_out=50, content="hello"):
    class U:
        input_tokens = tokens_in
        output_tokens = tokens_out
    class R:
        usage = U()
        pass
    r = R()
    r.content = content
    return r


@pytest.mark.asyncio
async def test_client_records_cost(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)
    with patch.object(client, "_raw_call", new=AsyncMock(return_value=_stub_resp())):
        await client.complete(
            model="openrouter/anthropic/claude-haiku-4-5",
            messages=[{"role": "user", "content": "hi"}],
        )
    assert cm.total_usd > 0
    assert cm.by_provider["openrouter/anthropic/claude-haiku-4-5"]["calls"] == 1


@pytest.mark.asyncio
async def test_client_concurrency_semaphore(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm, max_concurrency=2)
    in_flight = {"count": 0, "peak": 0}

    async def fake_raw(*args, **kwargs):
        in_flight["count"] += 1
        in_flight["peak"] = max(in_flight["peak"], in_flight["count"])
        await asyncio.sleep(0.05)
        in_flight["count"] -= 1
        return _stub_resp(tokens_in=1, tokens_out=1)

    with patch.object(client, "_raw_call", side_effect=fake_raw):
        await asyncio.gather(*[
            client.complete(model="openrouter/anthropic/claude-haiku-4-5",
                            messages=[{"role": "user", "content": str(i)}])
            for i in range(10)
        ])
    assert in_flight["peak"] <= 2


class _FakeRateLimitError(Exception):
    pass


@pytest.mark.asyncio
async def test_client_retries_on_rate_limit(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm, max_concurrency=10)
    client._retry_max = 3
    client._rate_limit_exc_types = (_FakeRateLimitError,)

    attempts = {"n": 0}

    async def fake_raw(*args, **kwargs):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise _FakeRateLimitError("429")
        return _stub_resp(tokens_in=1, tokens_out=1)

    with patch("asyncio.sleep", new=AsyncMock()), \
         patch.object(client, "_raw_call", side_effect=fake_raw):
        await client.complete(model="openrouter/anthropic/claude-haiku-4-5",
                              messages=[{"role": "user", "content": "hi"}])
    assert attempts["n"] == 3
