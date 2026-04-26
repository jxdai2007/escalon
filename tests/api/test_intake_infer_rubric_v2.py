"""Tests for POST /api/intake/infer-rubric-v2."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_infer_rubric_v2_returns_prefill_payload(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "task_family": "api-chaining",
        "rubric": {"criteria": [{"name": "accuracy", "description": "Right tool", "weight": 1.0}]},
        "calibration": [{"input": "Task input 1", "output": "Task output 1", "scores": {"accuracy": 4}}],
        "provenance": {
            "synthesised_task_description": "Build an onboarding agent.",
            "family_rationale": "Multi-step API work.",
        },
        "warnings": [],
    }
    infer_mock = AsyncMock(return_value=payload)

    monkeypatch.setattr("escalon.api.intake.infer_rubric_v2", infer_mock)

    res = client.post(
        "/api/intake/infer-rubric-v2",
        json={
            "source": "task_list",
            "description": "Build an onboarding agent from examples.",
            "values_text": "Be reliable.",
            "task_list": [{"title": "Review ticket", "task_type": "triage", "input": "Bug report text"}],
            "repo_url": "https://github.com/example/repo",
            "repo_path": "/tmp/repo",
        },
    )

    assert res.status_code == 200, res.text
    assert res.json() == payload
    infer_mock.assert_awaited_once_with(
        {
            "source": "task_list",
            "description": "Build an onboarding agent from examples.",
            "values_text": "Be reliable.",
            "tasks": [{"title": "Review ticket", "task_type": "triage", "input": "Bug report text"}],
            "repo_url": "https://github.com/example/repo",
            "repo_path": "/tmp/repo",
        }
    )


def test_infer_rubric_v2_empty_task_list_returns_422(client: TestClient) -> None:
    res = client.post(
        "/api/intake/infer-rubric-v2",
        json={
            "source": "task_list",
            "task_list": [],
        },
    )

    assert res.status_code == 422, res.text
    assert "task_list" in res.text
    assert "at least one task" in res.text
