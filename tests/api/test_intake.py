"""Tests for POST /api/intake/infer (used by wizard step 2->3 transition)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "loops.db"))
    from escalon.api.main import app
    return TestClient(app)


def test_intake_infer_returns_full_payload(client):
    canned_response = (
        '{"spec": {"block_prompt": "p", "model": "openrouter/anthropic/claude-sonnet-4-5", '
        '"max_tokens": 80, "temperature": 0.85, "task_description": "t"}, '
        '"rubric": {"criteria": ['
        '{"name": "a", "description": "x", "weight": 0.5}, '
        '{"name": "b", "description": "y", "weight": 0.5}]}, '
        '"calibration_seed_intermediates": [{"input": "i", "output": "o"}]}'
    )

    async def fake_complete(*args, **kw):
        return canned_response

    with patch("escalon.eval.client.LLMClient.complete",
               new=AsyncMock(side_effect=fake_complete)):
        resp = client.post("/api/intake/infer", json={
            "description": "an agent that writes dark humor",
            "values_text": "brevity",
            "good_examples": ["why did the..."],
            "bad_examples": ["roses are red"],
        })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "spec" in body
    assert "rubric" in body
    assert "calibration_seed_intermediates" in body
    assert "warnings" in body
    assert body["spec"]["block_prompt"] == "p"
    assert len(body["rubric"]["criteria"]) == 2


def test_intake_infer_empty_description_returns_fallback(client):
    """Empty description triggers fallback payload, surfaced via warnings."""
    resp = client.post("/api/intake/infer", json={"description": ""})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["warnings"], "fallback should surface a warning"


def test_intake_infer_only_description_required(client):
    """All fields except description are optional."""
    canned_response = (
        '{"spec": {"block_prompt": "p", "model": "m", "max_tokens": 80, "temperature": 0.7, "task_description": "t"}, '
        '"rubric": {"criteria": [{"name": "a", "description": "x", "weight": 1.0}]}, '
        '"calibration_seed_intermediates": []}'
    )

    async def fake_complete(*args, **kw):
        return canned_response

    with patch("escalon.eval.client.LLMClient.complete",
               new=AsyncMock(side_effect=fake_complete)):
        resp = client.post("/api/intake/infer", json={
            "description": "an X agent",
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["spec"]["block_prompt"] == "p"
