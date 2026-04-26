"""Tests for source=agent_spec bakeoff creation (T2.2)."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app

VALID_SPEC = {
    "agent_id": "solo_generic",
    "archetype": "solo",
    "task_description": "write a haiku about the ocean",
    "blocks": [
        {
            "id": "block0",
            "name": "generator",
            "prompt": "write a haiku",
            "model": "anthropic/claude-haiku-4.5",
            "max_tokens": 64,
            "temperature": 0.7,
        }
    ],
    "meta": {},
}

VALID_MODELS = ["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"]


@pytest.fixture()
def client():
    return TestClient(app)


def _fake_tasks():
    from escalon.bakeoff.config import BakeoffTask
    return [
        BakeoffTask(
            id=f"t{i}",
            title=f"task {i}",
            task_type="creative",
            input=f"input {i}",
            ideal_output=None,
            ideal_output_source="llm",
            rubric={"criteria": [{"name": "quality", "description": "good", "weight": 1.0}]},
            source_files=[],
            accepted=True,
        )
        for i in range(1, 4)
    ]


def test_post_agent_spec_creates_proposing_bakeoff(client):
    """source=agent_spec creates bakeoff with status=proposing (background expand)."""
    fake = AsyncMock(return_value=_fake_tasks())
    with patch("escalon.bakeoff.api.expand_intent_to_tasks", fake):
        res = client.post("/api/bakeoffs", json={
            "source": "agent_spec",
            "spec_json_content": json.dumps(VALID_SPEC),
            "models": VALID_MODELS,
            "evaluator": "rubric",
        })
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] in {"proposing", "ready"}
    assert "id" in body


def test_post_agent_spec_missing_spec_json_returns_422(client):
    res = client.post("/api/bakeoffs", json={
        "source": "agent_spec",
        "models": VALID_MODELS,
    })
    assert res.status_code == 422


def test_post_agent_spec_invalid_json_returns_422(client):
    res = client.post("/api/bakeoffs", json={
        "source": "agent_spec",
        "spec_json_content": "not valid json {{{",
        "models": VALID_MODELS,
    })
    assert res.status_code == 422


def test_post_agent_spec_missing_blocks_returns_422(client):
    bad_spec = {**VALID_SPEC, "blocks": []}
    res = client.post("/api/bakeoffs", json={
        "source": "agent_spec",
        "spec_json_content": json.dumps(bad_spec),
        "models": VALID_MODELS,
    })
    assert res.status_code == 422


def test_post_agent_spec_missing_task_description_returns_422(client):
    bad_spec = {k: v for k, v in VALID_SPEC.items() if k != "task_description"}
    res = client.post("/api/bakeoffs", json={
        "source": "agent_spec",
        "spec_json_content": json.dumps(bad_spec),
        "models": VALID_MODELS,
    })
    assert res.status_code == 422


def test_existing_sources_unaffected(client):
    """Regression: task_list source still works."""
    from escalon.bakeoff.config import BakeoffTask
    task = BakeoffTask(
        id="t1", title="t", task_type="creative", input="hi",
        ideal_output=None, ideal_output_source="user",
        rubric={"criteria": []}, source_files=[], accepted=True,
    )
    res = client.post("/api/bakeoffs", json={
        "source": "task_list",
        "tasks": [task.model_dump()],
        "models": VALID_MODELS,
    })
    assert res.status_code == 201
    assert res.json()["status"] == "ready"
