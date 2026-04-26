import pytest
from unittest.mock import AsyncMock

from escalon.eval.council import CouncilConfig, Seat, score_seat
from escalon.eval.openrouter_client import ChatResult
from escalon.api.models import Rubric, RubricCriterion


@pytest.mark.asyncio
async def test_seat_score_parses_normalized_score():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='{"score": 0.72, "justification": "clear and concise"}',
        tokens_in=120, tokens_out=30, model="x",
    ))
    seat = Seat(model="anthropic/claude-haiku", persona="ruthless_critic")
    rubric = Rubric(criteria=[RubricCriterion(name="quality", description="d", weight=1.0)])

    result = await score_seat(
        seat=seat,
        client=fake_client,
        trace_input="hi",
        trace_output="hello world",
        rubric=rubric,
        ideal_output=None,
    )

    assert result.score == pytest.approx(0.72)
    assert result.justification == "clear and concise"
    assert result.tokens_in == 120
    assert result.tokens_out == 30


@pytest.mark.asyncio
async def test_seat_score_clamps_out_of_range():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='{"score": 1.5, "justification": "too good"}',
        tokens_in=10, tokens_out=10, model="x",
    ))
    seat = Seat(model="x", persona="ship_now_pragmatist")
    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    result = await score_seat(seat=seat, client=fake_client, trace_input="i", trace_output="o", rubric=rubric, ideal_output=None)
    assert result.score == 1.0


@pytest.mark.asyncio
async def test_seat_score_handles_malformed_json():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='not json at all',
        tokens_in=10, tokens_out=10, model="x",
    ))
    seat = Seat(model="x", persona="user_advocate")
    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    result = await score_seat(seat=seat, client=fake_client, trace_input="i", trace_output="o", rubric=rubric, ideal_output=None)
    assert result is None
