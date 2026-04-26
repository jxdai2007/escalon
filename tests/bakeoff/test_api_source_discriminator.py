"""POST /api/bakeoffs source discriminator (codebase | task_list | intent).
Spec §4.12. Phase 12 plan, task 1."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from escalon.api.main import app
from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffCreateRequest, BakeoffTask


@pytest.fixture
def client():
    return TestClient(app)


def _sample_task(idx: int) -> BakeoffTask:
    return BakeoffTask(
        id=f"t{idx}",
        title=f"sample task {idx}",
        task_type="creative",
        input=f"input {idx}",
        ideal_output=None,
        ideal_output_source="user",
        rubric=Rubric(criteria=[
            RubricCriterion(name="quality", description="overall", weight=1.0),
        ]),
        source_files=[],
        accepted=True,
    )


def test_codebase_source_accepts_repo_url():
    req = BakeoffCreateRequest(
        source="codebase",
        repo_url="https://github.com/owner/repo",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "codebase"


def test_task_list_source_accepts_tasks():
    req = BakeoffCreateRequest(
        source="task_list",
        tasks=[_sample_task(1)],
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "task_list"
    assert req.tasks is not None
    assert len(req.tasks) == 1


def test_intent_source_accepts_description():
    req = BakeoffCreateRequest(
        source="intent",
        description="generate dark humor jokes",
        values_text="brevity, no cruelty",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "intent"
    assert req.description == "generate dark humor jokes"


def test_codebase_without_repo_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="codebase",
            models=["openai/gpt-4o-mini"],
        )


def test_task_list_without_tasks_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="task_list",
            models=["openai/gpt-4o-mini"],
        )


def test_intent_without_description_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="intent",
            models=["openai/gpt-4o-mini"],
        )


def test_legacy_request_without_source_defaults_to_codebase():
    """Back-compat: existing /bakeoff/new clients submit without `source`.
    They send `repo_url`; we treat that as `source='codebase'` implicitly."""
    req = BakeoffCreateRequest(
        repo_url="https://github.com/owner/repo",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "codebase"


def test_request_with_neither_source_nor_repo_fails():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            models=["openai/gpt-4o-mini"],
        )


def test_post_task_list_creates_ready_bakeoff(client):
    res = client.post("/api/bakeoffs", json={
        "source": "task_list",
        "tasks": [
            _sample_task(1).model_dump(),
            _sample_task(2).model_dump(),
            _sample_task(3).model_dump(),
        ],
        "models": ["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"],
        "evaluator": "rubric",
    })
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "ready"
    bakeoff_id = body["id"]

    # GET should return tasks in the body (already persisted).
    get = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get.status_code == 200
    data = get.json()
    assert data["status"] == "ready"
    assert len(data["tasks"]) == 3
    assert data["tasks"][0]["id"] == "t1"
    assert data["models"] == ["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"]


def test_post_task_list_with_no_tasks_returns_422(client):
    """Validator rejection surfaces as 422 from FastAPI."""
    res = client.post("/api/bakeoffs", json={
        "source": "task_list",
        "tasks": [],
        "models": ["openai/gpt-4o-mini"],
    })
    assert res.status_code == 422


def test_post_legacy_codebase_path_still_works(client):
    """Pre-P12 callers send {repo_url, models, ...} without `source`. The
    back-compat path in BakeoffCreateRequest.model_validator must still allow
    this AND the codebase background task must still run."""
    from unittest.mock import AsyncMock, patch
    fake_tasks = [_sample_task(1)]
    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        res = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
        })
    assert res.status_code == 201
    body = res.json()
    # Status starts as "proposing"; FastAPI's TestClient runs background tasks
    # to completion before the with-block exits, so a follow-up GET sees "ready".
    assert body["status"] in {"proposing", "ready"}


def test_post_intent_kicks_off_expansion(client, monkeypatch):
    """source=intent triggers expand_intent_to_tasks in the background.
    We patch the expander to a fast fake so the test is deterministic."""

    fake_tasks = [_sample_task(1)]

    async def fake_expand(**kwargs):
        return fake_tasks

    monkeypatch.setattr(
        "escalon.bakeoff.api.expand_intent_to_tasks", fake_expand,
    )

    res = client.post("/api/bakeoffs", json={
        "source": "intent",
        "description": "tell short jokes",
        "values_text": "brevity",
        "models": ["openai/gpt-4o-mini"],
    })
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "proposing"
    bakeoff_id = body["id"]

    # FastAPI's TestClient flushes background tasks before the with-block
    # exits, so a follow-up GET should see status="ready" and tasks present.
    get = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get.status_code == 200
    data = get.json()
    assert data["status"] == "ready"
    assert len(data["tasks"]) == 1
    assert data["tasks"][0]["id"] == "t1"
