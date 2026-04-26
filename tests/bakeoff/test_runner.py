import pytest
from unittest.mock import AsyncMock, MagicMock

from escalon.bakeoff.runner import run_bakeoff
from escalon.bakeoff.config import BakeoffTask, Bakeoff
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.base import EvaluatorResult
from escalon.api.models import Rubric, RubricCriterion


def _make_task(id):
    return BakeoffTask(
        id=id, title=id, task_type="refactor",
        input=f"task-{id}-input", ideal_output="ideal",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )


@pytest.mark.asyncio
async def test_runner_executes_all_cells(tmp_path):
    storage = BakeoffStorage(tmp_path / "b.db"); storage.init_schema()
    storage.insert_bakeoff(Bakeoff(id="b1", models=["m1", "m2"], evaluator="rubric"))
    tasks = [_make_task("t1"), _make_task("t2")]
    storage.insert_tasks("b1", tasks)

    fake_executor = AsyncMock()
    fake_executor.run = AsyncMock(side_effect=lambda model, prompt: f"output:{model}:{prompt[:5]}")

    fake_evaluator = AsyncMock()
    fake_evaluator.score = AsyncMock(return_value=EvaluatorResult(
        score=0.8, per_criterion={"q": 0.8}, metadata={"x": 1}, cost_usd=0.001, latency_ms=100,
    ))

    progress_events = []
    async def on_progress(ev): progress_events.append(ev)

    await run_bakeoff(
        bakeoff_id="b1",
        models=["m1", "m2"],
        tasks=tasks,
        executor=fake_executor,
        evaluator=fake_evaluator,
        storage=storage,
        on_progress=on_progress,
    )

    matrix = storage.get_matrix("b1")
    assert len(matrix) == 4
    assert all(r.score == 0.8 for r in matrix)
    # Progress events: 4 cell_done + 1 bakeoff_complete
    assert any(e.get("event") == "bakeoff_complete" for e in progress_events)


@pytest.mark.asyncio
async def test_runner_tolerates_executor_failure(tmp_path):
    storage = BakeoffStorage(tmp_path / "b.db"); storage.init_schema()
    storage.insert_bakeoff(Bakeoff(id="b1", models=["m1"], evaluator="rubric"))
    tasks = [_make_task("t1"), _make_task("t2"), _make_task("t3")]
    storage.insert_tasks("b1", tasks)

    call_count = {"n": 0}
    fake_executor = AsyncMock()
    async def flaky(model, prompt):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("boom")
        return "ok"
    fake_executor.run = flaky

    fake_evaluator = AsyncMock()
    fake_evaluator.score = AsyncMock(return_value=EvaluatorResult(
        score=0.7, per_criterion={"q": 0.7}, metadata={}, cost_usd=0.001, latency_ms=100,
    ))

    await run_bakeoff(
        bakeoff_id="b1",
        models=["m1"],
        tasks=tasks,
        executor=fake_executor,
        evaluator=fake_evaluator,
        storage=storage,
    )

    matrix = storage.get_matrix("b1")
    assert len(matrix) == 2  # 1 cell errored
