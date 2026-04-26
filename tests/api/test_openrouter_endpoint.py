import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app
from escalon.eval.openrouter_client import ModelInfo


@pytest.fixture
def client():
    return TestClient(app)


def test_list_openrouter_models_returns_catalog(client):
    fake_models = [
        ModelInfo(id="openai/gpt-4o-mini", context_length=128000, prompt_price_per_token=0.00000015),
        ModelInfo(id="anthropic/claude-haiku", context_length=200000, prompt_price_per_token=0.00000025),
    ]
    with patch("escalon.api.openrouter._fetch_models", AsyncMock(return_value=fake_models)):
        from escalon.api.openrouter import _cache
        _cache.clear()
        resp = client.get("/api/openrouter/models")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["models"]) == 2
    assert body["models"][0]["id"] == "openai/gpt-4o-mini"


def test_list_openrouter_models_uses_cache(client):
    from escalon.api.openrouter import _cache
    _cache.clear()
    fake_models = [ModelInfo(id="x", context_length=1, prompt_price_per_token=0.0)]
    with patch("escalon.api.openrouter._fetch_models", AsyncMock(return_value=fake_models)) as mock_fetch:
        client.get("/api/openrouter/models")
        client.get("/api/openrouter/models")
        assert mock_fetch.call_count == 1
