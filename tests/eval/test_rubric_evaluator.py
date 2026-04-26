import pytest
from escalon.eval.base import EvaluatorResult, Evaluator
from escalon.eval.rubric import RubricEvaluator, TrajectoryEval
from escalon.api.models import Rubric, RubricCriterion
from escalon.agents.base import Trace


@pytest.mark.asyncio
async def test_rubric_evaluator_returns_normalized_score(monkeypatch):
    rubric = Rubric(criteria=[RubricCriterion(name="quality", description="d", weight=1.0)])
    trace = Trace(agent_id="test", input={"task": "hi"}, final_output="ok")

    async def fake_evaluate_trajectory(self, task_description, rubric, steps):
        return TrajectoryEval(
            per_step=[],
            per_dim_weighted={"quality": 4.0},
            total=4.0,
            field_meta={"rationale": "ok"},
        )

    monkeypatch.setattr(RubricEvaluator, "evaluate_trajectory", fake_evaluate_trajectory)

    evaluator = RubricEvaluator(judge_model="anthropic/claude-haiku")
    result = await evaluator.score(trace=trace, rubric=rubric, ideal_output=None)

    assert isinstance(result, EvaluatorResult)
    assert result.score == pytest.approx(4.0 / 5.0)
    assert result.per_criterion == {"quality": pytest.approx(4.0 / 5.0)}
    assert result.metadata.get("rationale") == "ok"


def test_rubric_evaluator_conforms_to_protocol():
    evaluator = RubricEvaluator(judge_model="anthropic/claude-haiku")
    assert isinstance(evaluator, Evaluator)
