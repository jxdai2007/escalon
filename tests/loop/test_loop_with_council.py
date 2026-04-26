"""
Task 15 — End-to-end smoke: CouncilEvaluator produces eval_metadata.council.

Two tests:
  1. test_council_evaluator_metadata_flows_to_evaluator_result
     Plumbing-level: CouncilEvaluator.score returns EvaluatorResult with
     metadata["council"] fully populated (n_returned, mean, std, …).
     Uses monkeypatched score_seat so no real network calls are made.

  2. test_loop_with_council_evaluator
     Full E2E: skipped until the loop harness exposes a run_one_iter / fake
     executor helper that avoids real LLM calls. The TODO below marks exactly
     what is needed to un-skip it.
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock

from escalon.eval.council import (
    CouncilConfig,
    CouncilEvaluator,
    Seat,
    SeatResult,
)
from escalon.api.models import Rubric, RubricCriterion


# ---------------------------------------------------------------------------
# Plumbing-level test (Task 15 core signal-flow proof)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_council_evaluator_metadata_flows_to_evaluator_result(monkeypatch):
    """CouncilEvaluator.score returns EvaluatorResult with metadata['council'] populated."""

    async def fake_score_seat(*, seat, **kwargs):
        return SeatResult(seat=seat, score=0.7, justification="ok", tokens_in=10, tokens_out=10)

    monkeypatch.setattr("escalon.eval.council.score_seat", AsyncMock(side_effect=fake_score_seat))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    class FakeTrace:
        input = "what is 2+2?"
        output = "4"

    cfg = CouncilConfig(seats=10, quorum_threshold=0.5, concurrency=8)
    rubric = Rubric(criteria=[RubricCriterion(name="quality", description="correctness", weight=1.0)])

    evaluator = CouncilEvaluator(config=cfg, openrouter_client=AsyncMock())
    result = await evaluator.score(trace=FakeTrace(), rubric=rubric, ideal_output=None)

    council = result.metadata["council"]

    # All seats return score 0.7 so quorum (>=50%) is always met
    assert council["n_returned"] >= 5, f"Expected >=5 returned seats, got {council['n_returned']}"
    assert "mean" in council, "council dict missing 'mean'"
    assert "std" in council, "council dict missing 'std'"
    assert "n_intended" in council, "council dict missing 'n_intended'"
    assert result.score > 0.0, f"Expected positive score, got {result.score}"
    # With all seats scoring 0.7 the mean should be exactly 0.7
    assert abs(result.score - 0.7) < 1e-6, f"Expected mean 0.7, got {result.score}"


# ---------------------------------------------------------------------------
# Full E2E test (skipped until loop harness supports fake executor)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_loop_with_council_evaluator(monkeypatch):
    """
    End-to-end: 1-iter loop with evaluator='council' produces a lineage node
    whose eval_metadata["council"]["n_returned"] is >= quorum * seats.

    TODO to un-skip:
      1. Expose a run_one_iter(cfg, executor=...) helper (or equivalent) in
         tests/loop/conftest.py that accepts a fake executor so no real LLM
         calls are made.
      2. Build a LoopConfig with evaluator="council" and the fake executor.
      3. Call run_one_iter, capture the returned LineageNode.
      4. Assert node.eval_metadata["council"]["n_returned"] >= quorum * seats.
    """
    pytest.skip(
        "Pending: loop harness needs a fake executor helper in conftest before "
        "this test can wire up to the full engine. "
        "test_council_evaluator_metadata_flows_to_evaluator_result already proves "
        "the council → EvaluatorResult signal flow."
    )
