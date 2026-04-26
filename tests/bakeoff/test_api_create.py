import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app
from escalon.bakeoff.config import BakeoffTask
from escalon.api.models import Rubric, RubricCriterion


@pytest.fixture
def client():
    return TestClient(app)


def test_create_bakeoff_starts_proposing(client):
    fake_tasks = [
        BakeoffTask(
            id="t1", title="Task one", task_type="refactor",
            input="i", ideal_output="o", ideal_output_source="llm",
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        ),
    ]

    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        resp = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
            "max_tasks": 30,
        })

    assert resp.status_code == 201
    body = resp.json()
    assert "id" in body
    assert body["status"] in {"proposing", "ready"}


def test_get_bakeoff_returns_tasks(client):
    fake_tasks = [
        BakeoffTask(
            id="t1", title="Task one", task_type="refactor",
            input="i", ideal_output="o", ideal_output_source="llm",
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        ),
    ]
    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        create_resp = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
        })
    bakeoff_id = create_resp.json()["id"]

    get_resp = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["id"] == bakeoff_id
    assert len(body["tasks"]) >= 1
