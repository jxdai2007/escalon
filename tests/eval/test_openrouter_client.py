import pytest
from escalon.eval.openrouter_client import OpenRouterClient, RateLimitError


@pytest.mark.asyncio
async def test_chat_completion_returns_content(httpx_mock):
    httpx_mock.add_response(
        url="https://openrouter.ai/api/v1/chat/completions",
        method="POST",
        json={
            "choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )
    client = OpenRouterClient(api_key="test")
    result = await client.chat(
        model="anthropic/claude-haiku",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert result.content == "hello"
    assert result.tokens_in == 10
    assert result.tokens_out == 5


@pytest.mark.asyncio
async def test_chat_retries_on_429(httpx_mock):
    httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    httpx_mock.add_response(
        json={"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
    )
    client = OpenRouterClient(api_key="test", max_retries=3, base_backoff_ms=1)
    result = await client.chat(
        model="anthropic/claude-haiku",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert result.content == "ok"


@pytest.mark.asyncio
async def test_chat_gives_up_after_max_retries(httpx_mock):
    for _ in range(4):
        httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    client = OpenRouterClient(api_key="test", max_retries=3, base_backoff_ms=1)
    with pytest.raises(RateLimitError):
        await client.chat(
            model="anthropic/claude-haiku",
            messages=[{"role": "user", "content": "hi"}],
        )


@pytest.mark.asyncio
async def test_list_models_returns_catalog(httpx_mock):
    httpx_mock.add_response(
        url="https://openrouter.ai/api/v1/models",
        method="GET",
        json={"data": [
            {"id": "openai/gpt-4o-mini", "context_length": 128000, "pricing": {"prompt": "0.0000015"}},
            {"id": "anthropic/claude-haiku", "context_length": 200000, "pricing": {"prompt": "0.0000025"}},
        ]},
    )
    client = OpenRouterClient(api_key="test")
    models = await client.list_models()
    assert len(models) == 2
    assert models[0].id == "openai/gpt-4o-mini"
