"""Tests for escalon.eval.rubric aggregation math with a stubbed LLM client."""

from __future__ import annotations

import pytest

from escalon.api.models import Rubric, RubricCriterion
from escalon.eval.rubric import RubricEvaluator


class FakeClient:
    """Returns canned JSON responses per (step_index, criterion_name)."""

    def __init__(self, canned: dict[tuple[int, str], dict]) -> None:
        self.canned = canned
        self.calls = 0

    async def complete(self, model, messages, **kwargs):  # noqa: ANN001
        self.calls += 1
        # Extract step index + dim from the user prompt.
        content = messages[0]["content"]
        # The eval prompt has "STEP {k}/{total_steps}" and "CRITERION:\n{dim_name} —"
        import re
        k_match = re.search(r"STEP (\d+)/", content)
        dim_match = re.search(r"CRITERION:\s*\n(\S+)", content)
        k = int(k_match.group(1)) - 1 if k_match else 0
        dim = dim_match.group(1) if dim_match else ""
        obj = self.canned.get((k, dim), {"score": 3, "confidence": 0.5, "rationale": "default"})
        import json as _j
        return _j.dumps(obj)


@pytest.mark.asyncio
async def test_aggregation_single_step_single_dim() -> None:
    rubric = Rubric(criteria=[RubricCriterion(name="x", description="x", weight=1.0)])
    client = FakeClient({(0, "x"): {"score": 5, "confidence": 1.0, "rationale": ""}})
    ev = RubricEvaluator(judge_model="stub", client=client)  # type: ignore[arg-type]
    res = await ev.evaluate_trajectory("t", rubric, ["step0"])
    assert res.per_dim_weighted["x"] == pytest.approx(5.0)
    assert res.total == pytest.approx(5.0)


@pytest.mark.asyncio
async def test_aggregation_confidence_zero_silences_score() -> None:
    # conf=0 → step shouldn't influence dim score
    rubric = Rubric(criteria=[RubricCriterion(name="x", description="x", weight=1.0)])
    client = FakeClient({
        (0, "x"): {"score": 5, "confidence": 0.0, "rationale": ""},
        (1, "x"): {"score": 5, "confidence": 0.0, "rationale": ""},
    })
    ev = RubricEvaluator(judge_model="stub", client=client)  # type: ignore[arg-type]
    res = await ev.evaluate_trajectory("t", rubric, ["s0", "s1"])
    assert res.per_dim_weighted["x"] == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_recency_decay_monotonic() -> None:
    # Later steps weight more (λ=0.5 default).
    # Put score=5 on last step only, score=1 on first.
    rubric = Rubric(criteria=[RubricCriterion(name="x", description="x", weight=1.0)])
    client = FakeClient({
        (0, "x"): {"score": 1, "confidence": 1.0},
        (1, "x"): {"score": 5, "confidence": 1.0},
    })
    ev = RubricEvaluator(judge_model="stub", client=client)  # type: ignore[arg-type]
    res = await ev.evaluate_trajectory("t", rubric, ["s0", "s1"])
    # weighted should skew toward 5 (later step), i.e. > 3 (plain mean)
    assert res.per_dim_weighted["x"] > 3.0


@pytest.mark.asyncio
async def test_criterion_weight_normalization() -> None:
    # Two dims with different weights; total is weighted mean of dim scores
    rubric = Rubric(criteria=[
        RubricCriterion(name="a", description="a", weight=3.0),
        RubricCriterion(name="b", description="b", weight=1.0),
    ])
    client = FakeClient({
        (0, "a"): {"score": 5, "confidence": 1.0},
        (0, "b"): {"score": 1, "confidence": 1.0},
    })
    ev = RubricEvaluator(judge_model="stub", client=client)  # type: ignore[arg-type]
    res = await ev.evaluate_trajectory("t", rubric, ["s0"])
    # Expected: (3/4)*5 + (1/4)*1 = 4.0
    assert res.total == pytest.approx(4.0)


@pytest.mark.asyncio
async def test_dim_filter_pass_and_fail() -> None:
    rubric = Rubric(criteria=[
        RubricCriterion(name="a", description="a", weight=1.0),
        RubricCriterion(name="b", description="b", weight=1.0),
    ])
    # a=5 (strong), b=1 (fails threshold 2.5)
    client = FakeClient({
        (0, "a"): {"score": 5, "confidence": 1.0},
        (0, "b"): {"score": 1, "confidence": 1.0},
    })
    ev = RubricEvaluator(judge_model="stub", client=client, theta_j=2.5)  # type: ignore[arg-type]
    res = await ev.evaluate_trajectory("t", rubric, ["s0"])
    assert res.passed_dim_filter is False  # b fails
    # Filter-and-pair should reject evals that don't pass
    pairs = ev.filter_and_pair([res])
    assert pairs == []


@pytest.mark.asyncio
async def test_dim_filter_only_keeps_above_threshold() -> None:
    rubric = Rubric(criteria=[RubricCriterion(name="x", description="x", weight=1.0)])
    client_hi = FakeClient({(0, "x"): {"score": 5, "confidence": 1.0}})
    client_lo = FakeClient({(0, "x"): {"score": 1, "confidence": 1.0}})
    ev_hi = RubricEvaluator(judge_model="stub", client=client_hi, theta_j=2.5)  # type: ignore[arg-type]
    ev_lo = RubricEvaluator(judge_model="stub", client=client_lo, theta_j=2.5)  # type: ignore[arg-type]
    hi = await ev_hi.evaluate_trajectory("t", rubric, ["s0"])
    lo = await ev_lo.evaluate_trajectory("t", rubric, ["s0"])
    assert hi.passed_dim_filter and not lo.passed_dim_filter
    # Pair only forms if both pass the filter AND delta >= min
    pairs = ev_hi.filter_and_pair([hi, lo])
    assert pairs == []  # lo filtered out


# test_stage1_generate_stub_raises removed — Task 7 replaced the stub with a working
# implementation that makes a real LLM call via LLMClient. The stub-raises check is obsolete.
