import pytest
from escalon.eval.base import Evaluator, EvaluatorResult, StackedEvaluator
from escalon.eval.factory import build_evaluator
from escalon.eval.rubric import RubricEvaluator


def test_build_rubric_evaluator():
    ev = build_evaluator("rubric", models={"executor": "x", "judge": "anthropic/claude-haiku", "mutator": "z"})
    assert isinstance(ev, RubricEvaluator)
    assert isinstance(ev, Evaluator)


def test_build_stacked_evaluator():
    spec = {"name": "stacked", "members": [["rubric", 1.0], ["rubric", 2.0]]}
    ev = build_evaluator(spec, models={"executor": "x", "judge": "anthropic/claude-haiku", "mutator": "z"})
    assert isinstance(ev, StackedEvaluator)
    assert len(ev.members) == 2


def test_unknown_evaluator_raises():
    with pytest.raises(ValueError):
        build_evaluator("nonexistent", models={"executor": "x", "judge": "y", "mutator": "z"})
