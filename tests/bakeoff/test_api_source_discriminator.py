"""POST /api/bakeoffs source discriminator (codebase | task_list | intent).
Spec §4.12. Phase 12 plan, task 1."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gamma.api.main import app
from gamma.api.models import Rubric, RubricCriterion
from gamma.bakeoff.config import BakeoffCreateRequest, BakeoffTask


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
