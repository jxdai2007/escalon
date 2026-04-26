from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator


class EvaluatorResult(BaseModel):
    score: float
    per_criterion: dict[str, float] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0

    @field_validator("score")
    @classmethod
    def _score_range(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"score must be in [0, 1], got {v}")
        return v


@runtime_checkable
class Evaluator(Protocol):
    name: str

    async def score(
        self,
        trace,
        rubric,
        ideal_output: str | None = None,
    ) -> EvaluatorResult: ...


class StackedEvaluator:
    """Weighted combination of multiple evaluators."""

    name = "stacked"

    def __init__(self, members: list[tuple[Evaluator, float]]):
        if not members:
            raise ValueError("StackedEvaluator requires at least one member")
        self.members = members

    async def score(self, trace, rubric, ideal_output=None) -> EvaluatorResult:
        total_weight = sum(w for _, w in self.members)
        results = []
        for evaluator, weight in self.members:
            r = await evaluator.score(trace, rubric, ideal_output)
            results.append((r, weight, evaluator.name))

        weighted_score = sum(r.score * w for r, w, _ in results) / total_weight
        merged_per_criterion: dict[str, float] = {}
        for r, _, _ in results:
            merged_per_criterion.update(r.per_criterion)

        return EvaluatorResult(
            score=weighted_score,
            per_criterion=merged_per_criterion,
            metadata={"members": [name for _, _, name in results]},
            cost_usd=sum(r.cost_usd for r, _, _ in results),
            latency_ms=max((r.latency_ms for r, _, _ in results), default=0),
        )
