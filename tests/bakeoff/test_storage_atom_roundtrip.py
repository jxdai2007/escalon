"""Task 11 — BakeoffStorage persists and loads atom fields round-trip."""

import sqlite3
from datetime import datetime, timezone

import pytest

from escalon.bakeoff.config import Bakeoff, BakeoffResult
from escalon.bakeoff.storage import BakeoffStorage


@pytest.fixture()
def storage(tmp_path):
    from escalon.api.models import Rubric
    from escalon.bakeoff.config import BakeoffTask
    db_path = tmp_path / "test_bakeoff.db"
    s = BakeoffStorage(db_path)
    s.init_schema()
    # Insert a bakeoff row + task for FK
    s.insert_bakeoff(Bakeoff(id="b1", models=["m"]))
    task = BakeoffTask(
        id="t1", title="test", task_type="gen", input="x",
        ideal_output_source="user", rubric=Rubric(criteria=[]),
    )
    task2 = BakeoffTask(
        id="t2", title="legacy", task_type="gen", input="x",
        ideal_output_source="user", rubric=Rubric(criteria=[]),
    )
    s.insert_tasks("b1", [task, task2])
    return s


def test_insert_result_with_atoms(storage):
    r = BakeoffResult(
        bakeoff_id="b1",
        task_id="t1",
        model="openai/gpt-4.1-mini",
        score=0.8,
        tokens_in=100,
        tokens_out=50,
        reasoning_tokens=5,
        model_cost_usd=0.001,
        cap_hit_pct=0.25,
        score_per_1k_tok=5.33,
        completed_at=datetime.now(timezone.utc),
    )
    storage.insert_result(r)


def test_get_matrix_returns_atom_fields(storage):
    r = BakeoffResult(
        bakeoff_id="b1",
        task_id="t1",
        model="openai/gpt-4.1-mini",
        score=0.8,
        tokens_in=100,
        tokens_out=50,
        reasoning_tokens=5,
        model_cost_usd=0.001,
        cap_hit_pct=0.25,
        score_per_1k_tok=5.33,
        completed_at=datetime.now(timezone.utc),
    )
    storage.insert_result(r)
    results = storage.get_matrix("b1")
    assert len(results) == 1
    row = results[0]
    assert row.tokens_in == 100
    assert row.tokens_out == 50
    assert row.reasoning_tokens == 5
    assert row.model_cost_usd == pytest.approx(0.001)
    assert row.cap_hit_pct == pytest.approx(0.25)
    assert row.score_per_1k_tok == pytest.approx(5.33)


def test_get_matrix_atom_fields_default_zero_for_old_rows(storage):
    """Rows inserted without atom fields should load with zeros (schema migration)."""
    # Insert directly via raw SQL (simulates pre-migration row)
    storage._conn.execute(
        "INSERT INTO bakeoff_results "
        "(bakeoff_id, task_id, model, score, per_criterion, cost_usd, latency_ms, output, eval_metadata, completed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("b1", "t2", "legacy-model", 0.5, "{}", 0.0, 100, "", "{}", "2026-01-01T00:00:00+00:00"),
    )
    storage._conn.commit()
    results = storage.get_matrix("b1")
    row = next(r for r in results if r.task_id == "t2")
    assert row.tokens_in == 0
    assert row.model_cost_usd == 0.0
