"""POST /api/intake/expand-tasks — transient task expansion (no persistence).
Used by the T1.2 wizard preview to show LLM-proposed tasks before submission."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app
from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffTask


@pytest.fixture
def client():
    return TestClient(app)


def _fake_tasks() -> list[BakeoffTask]:
    return [
        BakeoffTask(
            id="t1", title="one", task_type="creative", input="i1",
            ideal_output=None, ideal_output_source="llm",
            rubric=Rubric(criteria=[
                RubricCriterion(name="q", description="x", weight=1.0),
            ]),
            source_files=[], accepted=True,
        ),
    ]


def test_expand_tasks_returns_inferred_tasks(client, monkeypatch):
    monkeypatch.setattr(
        "escalon.api.intake.expand_intent_to_tasks",
        AsyncMock(return_value=_fake_tasks()),
    )
    res = client.post("/api/intake/expand-tasks", json={
        "description": "tell jokes",
        "values_text": "brevity",
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert "tasks" in body
    assert len(body["tasks"]) == 1
    assert body["tasks"][0]["id"] == "t1"
    assert body["tasks"][0]["title"] == "one"


def test_expand_tasks_requires_description(client):
    res = client.post("/api/intake/expand-tasks", json={
        "values_text": "brevity",
    })
    assert res.status_code == 422


def test_expand_tasks_default_n(client, monkeypatch):
    """Default `n` is the expander's DEFAULT_N_TASKS (8)."""
    captured = {}

    async def fake(**kwargs):
        captured.update(kwargs)
        return _fake_tasks()

    monkeypatch.setattr("escalon.api.intake.expand_intent_to_tasks", fake)

    res = client.post("/api/intake/expand-tasks", json={
        "description": "x",
    })
    assert res.status_code == 200
    assert captured.get("n") == 8
