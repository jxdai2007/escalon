import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_patch_tasks_updates_acceptance(client):
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx1", models=["m"], evaluator="rubric", status="ready"))
    storage.insert_tasks("bx1", [BakeoffTask(
        id="tx1", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])

    resp = client.patch(f"/api/bakeoffs/bx1/tasks", json={
        "tasks": [{"id": "tx1", "accepted": False, "ideal_output": "user-supplied"}]
    })
    assert resp.status_code == 200

    body = client.get("/api/bakeoffs/bx1").json()
    assert body["tasks"][0]["accepted"] is False
    assert body["tasks"][0]["ideal_output"] == "user-supplied"
    assert body["tasks"][0]["ideal_output_source"] == "user"


def test_run_endpoint_kicks_off_runner(client):
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx2", models=["m1"], evaluator="rubric", status="ready"))
    storage.insert_tasks("bx2", [BakeoffTask(
        id="tx2", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])

    with patch("escalon.bakeoff.api.run_bakeoff", AsyncMock()):
        resp = client.post("/api/bakeoffs/bx2/run")
    assert resp.status_code == 202


def test_get_matrix_returns_results(client):
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx3", models=["m1"], evaluator="rubric", status="complete"))
    storage.insert_tasks("bx3", [BakeoffTask(
        id="tx3", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])
    storage.insert_result(BakeoffResult(
        bakeoff_id="bx3", task_id="tx3", model="m1",
        score=0.7, per_criterion={"q": 0.7}, cost_usd=0.001, latency_ms=100,
        output="x", eval_metadata={},
    ))

    resp = client.get("/api/bakeoffs/bx3/matrix")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["score"] == 0.7
