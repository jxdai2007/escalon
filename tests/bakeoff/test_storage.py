import pytest
from datetime import datetime, timezone
from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
from escalon.bakeoff.storage import BakeoffStorage
from escalon.api.models import Rubric, RubricCriterion


@pytest.fixture
def storage(tmp_path):
    s = BakeoffStorage(tmp_path / "bakeoff.db")
    s.init_schema()
    return s


def _make_bakeoff(id="b1"):
    return Bakeoff(
        id=id, repo_url="https://github.com/foo/bar",
        models=["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"],
        evaluator="rubric",
    )


def _make_task(id, bakeoff_id="b1"):
    return BakeoffTask(
        id=id, title=f"task-{id}", task_type="refactor",
        input="i", ideal_output="o", ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=["src/x.py"],
    )


def test_insert_and_get_bakeoff(storage):
    storage.insert_bakeoff(_make_bakeoff())
    b = storage.get_bakeoff("b1")
    assert b is not None
    assert b.repo_url == "https://github.com/foo/bar"
    assert len(b.models) == 2


def test_update_bakeoff_status(storage):
    storage.insert_bakeoff(_make_bakeoff())
    storage.update_bakeoff_status("b1", status="ready", progress={"completed": 0, "total": 30})
    b = storage.get_bakeoff("b1")
    assert b.status == "ready"
    assert b.progress["total"] == 30


def test_insert_tasks_and_list(storage):
    storage.insert_bakeoff(_make_bakeoff())
    tasks = [_make_task(f"t{i}") for i in range(3)]
    storage.insert_tasks("b1", tasks)
    listed = storage.list_tasks("b1")
    assert len(listed) == 3
    assert listed[0].id == "t0"


def test_insert_result_and_query(storage):
    storage.insert_bakeoff(_make_bakeoff())
    storage.insert_tasks("b1", [_make_task("t1")])
    result = BakeoffResult(
        bakeoff_id="b1", task_id="t1", model="openai/gpt-4o-mini",
        score=0.85, per_criterion={"q": 0.85}, cost_usd=0.001, latency_ms=1500,
        output="def f(): pass",
        eval_metadata={"council": {"mean": 0.85, "n_returned": 30}},
    )
    storage.insert_result(result)
    matrix = storage.get_matrix("b1")
    assert len(matrix) == 1
    assert matrix[0].score == 0.85
    assert matrix[0].eval_metadata["council"]["mean"] == 0.85


def test_idempotent_init_schema(storage, tmp_path):
    storage2 = BakeoffStorage(tmp_path / "bakeoff.db")
    storage2.init_schema()


def test_list_bakeoffs_paginates(storage):
    for i in range(5):
        storage.insert_bakeoff(_make_bakeoff(f"b{i}"))
    listed = storage.list_bakeoffs(limit=3)
    assert len(listed) == 3
