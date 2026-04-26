import pytest
from pydantic import ValidationError
from escalon.eval.base import EvaluatorResult, StackedEvaluator


def test_evaluator_result_normalizes_score():
    r = EvaluatorResult(score=0.5, per_criterion={"a": 0.5})
    assert r.score == 0.5
    assert r.metadata == {}
    assert r.cost_usd == 0.0
    assert r.latency_ms == 0


def test_evaluator_result_rejects_out_of_range_score():
    with pytest.raises(ValidationError):
        EvaluatorResult(score=1.5, per_criterion={})


@pytest.mark.asyncio
async def test_stacked_evaluator_weighted_mean():
    class FakeEval:
        name = "fake"
        def __init__(self, score):
            self._score = score
        async def score(self, trace, rubric, ideal_output=None):
            return EvaluatorResult(score=self._score, per_criterion={})

    stacked = StackedEvaluator([(FakeEval(0.8), 1.0), (FakeEval(0.4), 3.0)])
    result = await stacked.score(trace=None, rubric=None)
    assert result.score == pytest.approx(0.5)
    assert result.metadata["members"] == ["fake", "fake"]


@pytest.mark.asyncio
async def test_stacked_evaluator_propagates_per_criterion_union():
    class FakeEval:
        name = "fake"
        def __init__(self, score, per_criterion):
            self._score = score
            self._per = per_criterion
        async def score(self, trace, rubric, ideal_output=None):
            return EvaluatorResult(score=self._score, per_criterion=self._per)

    stacked = StackedEvaluator([
        (FakeEval(0.8, {"clarity": 0.9}), 1.0),
        (FakeEval(0.4, {"correctness": 0.4}), 1.0),
    ])
    result = await stacked.score(trace=None, rubric=None)
    assert "clarity" in result.per_criterion
    assert "correctness" in result.per_criterion
