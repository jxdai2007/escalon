import pytest
from unittest.mock import AsyncMock

from escalon.eval.council import (
    CouncilConfig,
    Seat,
    SeatResult,
    run_council,
)


@pytest.mark.asyncio
async def test_runner_returns_all_seats_on_success():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(5)]

    async def fake_score(*, seat, **kwargs):
        return SeatResult(seat=seat, score=0.7, justification="ok", tokens_in=10, tokens_out=10)

    cfg = CouncilConfig(quorum_threshold=0.5, concurrency=4)
    results = await run_council(
        seats=seats,
        score_fn=fake_score,
        config=cfg,
        trace_input="i",
        trace_output="o",
        rubric=None,
        ideal_output=None,
    )
    assert len(results) == 5
    assert all(r.score == 0.7 for r in results)


@pytest.mark.asyncio
async def test_runner_tolerates_partial_failure_above_quorum():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(10)]

    async def fake_score(*, seat, **kwargs):
        if seat.model in {"m0", "m1", "m2"}:
            return None
        return SeatResult(seat=seat, score=0.5, justification="ok", tokens_in=1, tokens_out=1)

    cfg = CouncilConfig(quorum_threshold=0.7)
    results = await run_council(
        seats=seats, score_fn=fake_score, config=cfg,
        trace_input="i", trace_output="o", rubric=None, ideal_output=None,
    )
    assert len(results) == 7


@pytest.mark.asyncio
async def test_runner_raises_quorum_failed_below_threshold():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(10)]

    async def fake_score(*, seat, **kwargs):
        if seat.model in {"m0", "m1", "m2", "m3", "m4"}:
            return None
        return SeatResult(seat=seat, score=0.5, justification="ok", tokens_in=1, tokens_out=1)

    cfg = CouncilConfig(quorum_threshold=0.7)
    from escalon.eval.council import QuorumFailed
    with pytest.raises(QuorumFailed):
        await run_council(
            seats=seats, score_fn=fake_score, config=cfg,
            trace_input="i", trace_output="o", rubric=None, ideal_output=None,
        )
