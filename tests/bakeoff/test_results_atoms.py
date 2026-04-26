"""Task 14 — GET /api/bakeoffs/{id}/matrix includes atom fields."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from escalon.bakeoff.config import Bakeoff, BakeoffResult
from escalon.api.main import app


@pytest.fixture()
def client():
    return TestClient(app)


def test_matrix_includes_atom_fields(client, _reset_bakeoff_storage):
    import escalon.bakeoff.api as bakeoff_api
    storage = bakeoff_api.get_storage()

    # Insert bakeoff + task + result with atom fields
    from escalon.api.models import Rubric
    from escalon.bakeoff.config import BakeoffTask
    b = Bakeoff(id="b-atoms", models=["m"])
    storage.insert_bakeoff(b)
    task = BakeoffTask(
        id="t-atoms", title="test", task_type="gen", input="x",
        ideal_output_source="user", rubric=Rubric(criteria=[]),
    )
    storage.insert_tasks("b-atoms", [task])

    r = BakeoffResult(
        bakeoff_id="b-atoms",
        task_id="t-atoms",
        model="openai/gpt-4.1-mini",
        score=0.9,
        tokens_in=200,
        tokens_out=100,
        reasoning_tokens=8,
        model_cost_usd=0.002,
        cap_hit_pct=0.49,
        score_per_1k_tok=3.0,
        completed_at=datetime.now(timezone.utc),
    )
    storage.insert_result(r)

    resp = client.get("/api/bakeoffs/b-atoms/matrix")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 1
    row = data["results"][0]
    assert row["tokens_in"] == 200
    assert row["tokens_out"] == 100
    assert row["reasoning_tokens"] == 8
    assert row["model_cost_usd"] == pytest.approx(0.002)
    assert row["cap_hit_pct"] == pytest.approx(0.49)
    assert row["score_per_1k_tok"] == pytest.approx(3.0)
