import pytest
from escalon.bakeoff.config import BakeoffTask, BakeoffResult, Bakeoff
from escalon.api.models import Rubric, RubricCriterion


def test_bakeoff_task_construction():
    task = BakeoffTask(
        id="t1",
        title="Refactor pagination",
        task_type="refactor",
        input="Fix the paginate() function",
        ideal_output="def paginate(...): ...",
        ideal_output_source="user",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=["src/api.py"],
    )
    assert task.id == "t1"
    assert task.ideal_output_source == "user"


def test_bakeoff_task_rejects_invalid_source():
    with pytest.raises(ValueError):
        BakeoffTask(
            id="t1", title="t", task_type="refactor", input="i",
            ideal_output=None, ideal_output_source="invalid",
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        )


def test_bakeoff_result_construction():
    r = BakeoffResult(
        bakeoff_id="b1", task_id="t1", model="openai/gpt-4o-mini",
        score=0.85, per_criterion={"q": 0.85},
        cost_usd=0.001, latency_ms=1500,
        output="def paginate(...): ...",
        eval_metadata={"council": {"mean": 0.85}},
    )
    assert r.score == 0.85


def test_bakeoff_status_default():
    b = Bakeoff(id="b1", repo_url="https://github.com/foo/bar", models=["m1", "m2"], evaluator="rubric")
    assert b.status == "proposing"
    assert b.tasks == []
