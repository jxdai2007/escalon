import pytest
from unittest.mock import AsyncMock, patch

from escalon.eval.base import Evaluator, EvaluatorResult
from escalon.eval.council import CouncilEvaluator, CouncilConfig, Seat, SeatResult
from escalon.api.models import Rubric, RubricCriterion


class _FakeTrace:
    def __init__(self, input: str = "i", output: str = "o"):
        self.input = input
        self.output = output


@pytest.mark.asyncio
async def test_council_evaluator_returns_normalized_score():
    cfg = CouncilConfig(seats=4, quorum_threshold=0.5, concurrency=4)

    async def fake_score_seat(*, seat, **kwargs):
        return SeatResult(seat=seat, score=0.4 if seat.model.endswith("a") else 0.6,
                          justification="x", tokens_in=10, tokens_out=10)

    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    trace = _FakeTrace(input="i", output="o")

    with patch("escalon.eval.council.score_seat", AsyncMock(side_effect=fake_score_seat)):
        evaluator = CouncilEvaluator(config=cfg, openrouter_client=AsyncMock())
        result = await evaluator.score(trace=trace, rubric=rubric, ideal_output=None)

    assert isinstance(result, EvaluatorResult)
    assert result.score == pytest.approx(0.5, abs=0.1)
    assert "council" in result.metadata
    assert result.metadata["council"]["n_returned"] == 4


def test_council_evaluator_conforms_to_protocol():
    e = CouncilEvaluator(config=CouncilConfig(), openrouter_client=AsyncMock())
    assert isinstance(e, Evaluator)


@pytest.mark.asyncio
async def test_council_evaluator_handles_quorum_failure():
    cfg = CouncilConfig(seats=4, quorum_threshold=0.7, concurrency=4)

    async def fake_score_seat(*, seat, **kwargs):
        return None  # all seats fail → 0% returned, below 70% quorum

    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    trace = _FakeTrace()

    with patch("escalon.eval.council.score_seat", AsyncMock(side_effect=fake_score_seat)):
        evaluator = CouncilEvaluator(config=cfg, openrouter_client=AsyncMock())
        result = await evaluator.score(trace=trace, rubric=rubric, ideal_output=None)

    assert result.metadata["council"]["quorum_failed"] is True
    assert result.score == 0.0
