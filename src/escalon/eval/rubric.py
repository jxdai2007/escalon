"""Rubric layer — AdaRubric-compatible interface with hand-written fallback.

DESIGN §5.2 three-stage pipeline:
  Stage 1 — rubric generation from task description (cached).
  Stage 2 — per-step confidence-weighted eval: K×N calls with recency decay.
  Stage 3 — DimensionAwareFilter: per-dim threshold θ_j (prevents masking).

For v0 we ship the hand-written fallback from DESIGN App D on the 3 reference agents
so the pipeline runs without AdaRubric. Stage 1 is pluggable to the vendor when ready.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

from ..api.models import Rubric as RubricModel
from ..api.models import RubricCriterion
from ..config import (
    ADARUBRIC_LAMBDA,
    ADARUBRIC_THETA_J,
    RUBRIC_JUDGE_MODEL,
)
from .base import EvaluatorResult
from .client import LLMClient

# --- Hand-written fallback rubrics (DESIGN App D) ---

RUBRIC_HUMOR = RubricModel(criteria=[
    RubricCriterion(name="surprise", description=(
        "Does the punchline violate an expectation in a non-obvious way? "
        "Score higher for unexpected turns, lower for predictable setups."), weight=1.0),
    RubricCriterion(name="coherence", description=(
        "Is the twist internally consistent with the setup? "
        "Higher for surprises that still make sense, lower for non-sequiturs."), weight=1.0),
    RubricCriterion(name="novelty", description=(
        "Would a reader say 'I haven't heard this before'? "
        "Higher for fresh material, lower for stock jokes."), weight=1.2),
    RubricCriterion(name="economy", description=(
        "Is the joke tight? Does every word earn its place?"), weight=0.8),
])

RUBRIC_CODER = RubricModel(criteria=[
    RubricCriterion(name="correctness", description=(
        "Pass@1 on unit tests. Binary 0 or 1 per problem."), weight=3.0),
    RubricCriterion(name="style", description=(
        "Is the code idiomatic Python? Good variable names? Appropriate abstractions?"), weight=1.0),
    RubricCriterion(name="efficiency", description=(
        "Is the solution unnecessarily long or complex? Count of lines + time complexity."),
        weight=0.5),
])

RUBRIC_RAG = RubricModel(criteria=[
    RubricCriterion(name="exact_match", description=(
        "Does the final answer exactly match the ground truth (normalized)?"), weight=3.0),
    RubricCriterion(name="reasoning_quality", description=(
        "Does the reasoning trace show clear multi-hop logic? "
        "Are intermediate facts used correctly?"), weight=1.0),
    RubricCriterion(name="tool_efficiency", description=(
        "Number of tool calls relative to minimum needed. "
        "Penalize redundant searches."), weight=0.5),
])

FALLBACK_RUBRICS: dict[str, RubricModel] = {
    "humor": RUBRIC_HUMOR,
    "coder": RUBRIC_CODER,
    "rag": RUBRIC_RAG,
}


# --- AdaRubric Stage 2: per-step confidence-weighted eval ---

@dataclass
class StepScore:
    step_idx: int
    dim: str
    score: float       # 1..N
    confidence: float  # 0..1
    rationale: str = ""


@dataclass
class TrajectoryEval:
    """Output of evaluate_trajectory. All fields are consumed by DimensionAwareFilter."""

    per_step: list[StepScore]
    per_dim_weighted: dict[str, float]  # s̃_j after recency decay + confidence weight
    total: float                         # S(τ) = Σ_j w_j · s̃_j
    passed_dim_filter: bool = False
    field_meta: dict[str, Any] = field(default_factory=dict)


_EVAL_SYSTEM = (
    "You are a rubric grader. For each (step, criterion) pair, return strict JSON: "
    '{"score": 1..5, "confidence": 0.0..1.0, "rationale": "one short sentence"}. '
    "No preamble, no code fences."
)

_EVAL_PROMPT = """TASK:
{task_description}

STEP {k}/{total_steps} — content:
{step_content}

CRITERION:
{dim_name} — {dim_description}

Grade the step on this criterion. Strict JSON only:
{{"score": 1..5, "confidence": 0.0..1.0, "rationale": "one short sentence"}}
"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_step_score(raw: str, step_idx: int, dim: str) -> StepScore:
    try:
        m = _JSON_RE.search(raw)
        if not m:
            return StepScore(step_idx, dim, 3.0, 0.0, f"parse-fail: {raw[:80]}")
        obj = json.loads(m.group(0))
        score = float(obj.get("score", 3))
        conf = max(0.0, min(1.0, float(obj.get("confidence", 0.5))))
        return StepScore(step_idx, dim, score, conf, str(obj.get("rationale", ""))[:160])
    except (json.JSONDecodeError, ValueError, TypeError):
        return StepScore(step_idx, dim, 3.0, 0.0, f"parse-fail: {raw[:80]}")


class RubricEvaluator:
    """AdaRubric-style evaluator over a trajectory, with hand-written rubric support.

    Stage 1 (generate rubric) is not yet wired — see `generate_rubric_from_task` TODO.
    Stage 2 (evaluate) and Stage 3 (DimensionAwareFilter) are implemented.
    """

    name = "rubric"

    def __init__(
        self,
        judge_model: str = RUBRIC_JUDGE_MODEL,
        *,
        lambda_: float = ADARUBRIC_LAMBDA,
        theta_j: float = ADARUBRIC_THETA_J,
        client: LLMClient | None = None,
    ) -> None:
        self.judge_model = judge_model
        self.lambda_ = lambda_
        self.theta_j = theta_j
        self.client = client or LLMClient()

    async def evaluate_trajectory(
        self,
        task_description: str,
        rubric: RubricModel,
        steps: list[str],
    ) -> TrajectoryEval:
        """Stage 2: per-step confidence-weighted eval with recency decay.

        K steps × N dims = K·N parallel judge calls. Aggregation:
            w_k = exp(λ·k / max(K-1, 1))
            s̃_j = Σ_k (s_{k,j} · c_{k,j} · w_k) / Σ_k w_k
            S(τ) = Σ_j (w_j_crit / Σ w_j_crit) · s̃_j
        """
        k_total = max(len(steps), 1)
        tasks: list[asyncio.Future] = []
        coords: list[tuple[int, str]] = []
        for k, step in enumerate(steps):
            for crit in rubric.criteria:
                coords.append((k, crit.name))
                prompt = _EVAL_PROMPT.format(
                    task_description=task_description,
                    k=k + 1,
                    total_steps=k_total,
                    step_content=step[:4000],
                    dim_name=crit.name,
                    dim_description=crit.description,
                )
                tasks.append(asyncio.ensure_future(
                    self.client.complete(
                        self.judge_model,
                        [{"role": "user", "content": prompt}],
                        max_tokens=200,
                        temperature=0.0,
                        system=_EVAL_SYSTEM,
                    )
                ))
        raws = await asyncio.gather(*tasks, return_exceptions=True)

        per_step: list[StepScore] = []
        for (k, dim), raw in zip(coords, raws, strict=True):
            if isinstance(raw, Exception):
                per_step.append(StepScore(k, dim, 3.0, 0.0, f"error: {type(raw).__name__}"))
            else:
                per_step.append(_parse_step_score(raw, k, dim))

        # Aggregate per-dim with recency decay.
        per_dim_weighted: dict[str, float] = {}
        denom = 0.0
        weights: list[float] = []
        for k in range(k_total):
            w = math.exp(self.lambda_ * k / max(k_total - 1, 1))
            weights.append(w)
            denom += w
        for crit in rubric.criteria:
            num = 0.0
            for s in per_step:
                if s.dim != crit.name:
                    continue
                num += s.score * s.confidence * weights[s.step_idx]
            per_dim_weighted[crit.name] = num / denom if denom > 0 else 0.0

        # Final trajectory score with criterion weights normalized.
        w_sum = sum(c.weight for c in rubric.criteria) or 1.0
        total = sum(c.weight / w_sum * per_dim_weighted[c.name] for c in rubric.criteria)

        passed = all(per_dim_weighted[c.name] >= self.theta_j for c in rubric.criteria)

        return TrajectoryEval(
            per_step=per_step,
            per_dim_weighted=per_dim_weighted,
            total=total,
            passed_dim_filter=passed,
            field_meta={"k_total": k_total, "n_calls": len(tasks)},
        )

    async def score(
        self,
        trace,
        rubric: RubricModel,
        ideal_output: str | None = None,
    ) -> EvaluatorResult:
        """Evaluate a Trace against a rubric and return a normalised EvaluatorResult.

        Extracts task_description and steps from the trace, calls evaluate_trajectory,
        then normalises the [0, 5] scores to [0, 1] by dividing by 5.0.
        """
        start = time.perf_counter()

        task_description = (
            trace.input.get("task", "") if isinstance(trace.input, dict) else str(trace.input)
        )
        if ideal_output:
            task_description = (
                f"{task_description}\n\nReference ideal output:\n{ideal_output}"
                if task_description
                else f"Task ideal output:\n{ideal_output}"
            )
        steps = [s.output for s in trace.steps] if trace.steps else [trace.final_output]

        # Surface efficiency signals to the judge so it can score token_efficiency
        # and turn_efficiency criteria. tokens_in/tokens_out live directly on TraceStep.
        n_turns = len(trace.steps) if trace.steps else 1
        total_tokens = sum(
            getattr(s, "tokens_in", 0) + getattr(s, "tokens_out", 0)
            for s in (trace.steps or [])
        )
        efficiency_line = (
            f"\n[efficiency metadata] turns={n_turns}, total_tokens={total_tokens}\n"
        )
        task_description_with_efficiency = efficiency_line + task_description

        traj_eval = await self.evaluate_trajectory(task_description_with_efficiency, rubric, steps)
        latency_ms = int((time.perf_counter() - start) * 1000)

        normalized = traj_eval.total / 5.0
        per_criterion = {k: v / 5.0 for k, v in traj_eval.per_dim_weighted.items()}

        return EvaluatorResult(
            score=normalized,
            per_criterion=per_criterion,
            metadata={
                "name": self.name,
                "rationale": traj_eval.field_meta.get("rationale", ""),
                **traj_eval.field_meta,
            },
            cost_usd=0.0,
            latency_ms=latency_ms,
        )

    def filter_and_pair(
        self,
        evals: list[TrajectoryEval],
        *,
        delta_min: float = 0.5,
    ) -> list[tuple[int, int]]:
        """Stage 3: DimensionAwareFilter pair selection. Returns index pairs (i, j) where
        eval[i] beats eval[j] by ≥ delta_min on total AND both pass per-dim threshold.
        """
        keep = [i for i, e in enumerate(evals) if e.passed_dim_filter]
        pairs: list[tuple[int, int]] = []
        for i in keep:
            for j in keep:
                if i == j:
                    continue
                if evals[i].total - evals[j].total >= delta_min:
                    pairs.append((i, j))
        return pairs


# --- Stage 1 — AdaRubric rubric generation from task description ---

_STAGE1_SYSTEM = (
    "You are an evaluation expert. Given a task description, produce a rubric as strict JSON "
    "with 3-6 criteria. Each criterion must have: "
    '"name" (snake_case, unique), "description" (1-2 sentences), "weight" (positive float). '
    "Weights must sum to exactly 1.0. No preamble, no code fences. "
    'Return only: {"criteria": [{"name": ..., "description": ..., "weight": ...}, ...]}'
)

_STAGE1_PROMPT = """Task description:
{task_description}

Generate a rubric with 3-6 criteria for evaluating outputs on this task.
Weights must sum to exactly 1.0. Strict JSON only — no code fences, no extra text."""

_STAGE1_RETRY_SYSTEM = (
    "You are an evaluation expert. Produce a rubric as strict JSON only. "
    "Output MUST be valid JSON starting with {{ and ending with }}. "
    "No markdown, no code fences, no explanation. "
    "Weights MUST sum to exactly 1.0. "
    'Schema: {"criteria": [{"name": "snake_case", "description": "1-2 sentences", "weight": 0.X}, ...]}'
)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def _parse_rubric_json(raw: str) -> RubricModel | None:
    """Extract and parse rubric JSON from LLM response. Returns None on failure."""
    # Strip code fences if present.
    fence_match = _CODE_FENCE_RE.search(raw)
    text = fence_match.group(1) if fence_match else raw

    # Try to find a JSON object.
    obj_match = _JSON_RE.search(text)
    if not obj_match:
        return None
    try:
        data = json.loads(obj_match.group(0))
    except json.JSONDecodeError:
        return None

    raw_criteria = data.get("criteria", [])
    if not raw_criteria or not isinstance(raw_criteria, list):
        return None

    criteria = []
    for item in raw_criteria:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        description = str(item.get("description", "")).strip()
        try:
            weight = float(item.get("weight", 0.0))
        except (TypeError, ValueError):
            weight = 0.0
        if name and description and weight > 0:
            criteria.append(RubricCriterion(name=name, description=description, weight=weight))

    if len(criteria) < 3:
        return None

    # Normalize weights to sum to 1.0.
    total = sum(c.weight for c in criteria) or 1.0
    criteria = [
        RubricCriterion(name=c.name, description=c.description, weight=round(c.weight / total, 6))
        for c in criteria
    ]
    return RubricModel(criteria=criteria)


async def generate_rubric_from_task(
    task_description: str,
    *,
    client: LLMClient | None = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> RubricModel:
    """AdaRubric Stage 1: generate a rubric (criteria list) from a task description.

    Makes 1 LLM call; retries once with a stricter prompt if parsing fails.
    Falls back to a generic rubric on second failure.

    Args:
        task_description: Natural-language description of the task.
        client: Optional LLMClient (creates one if not provided).
        model: Model to use for generation (default: RUBRIC_JUDGE_MODEL).

    Returns:
        RubricModel with 3-6 criteria, weights normalized to 1.0.
    """
    if client is None:
        client = LLMClient()

    prompt = _STAGE1_PROMPT.format(task_description=task_description.strip())

    # Attempt 1: standard prompt.
    raw = await client.complete(
        model,
        [{"role": "user", "content": prompt}],
        max_tokens=512,
        temperature=0.3,
        system=_STAGE1_SYSTEM,
    )
    rubric = _parse_rubric_json(raw)
    if rubric is not None:
        return rubric

    # Attempt 2: stricter prompt.
    raw2 = await client.complete(
        model,
        [{"role": "user", "content": prompt}],
        max_tokens=512,
        temperature=0.0,
        system=_STAGE1_RETRY_SYSTEM,
    )
    rubric2 = _parse_rubric_json(raw2)
    if rubric2 is not None:
        return rubric2

    # Fallback: generic 4-criterion rubric per DESIGN.md Appendix D guidance.
    return RubricModel(criteria=[
        RubricCriterion(
            name="relevance",
            description="Does the output directly address the task? Higher for on-topic responses.",
            weight=0.3,
        ),
        RubricCriterion(
            name="accuracy",
            description="Is the content factually correct and free of errors?",
            weight=0.3,
        ),
        RubricCriterion(
            name="clarity",
            description="Is the output clear, well-structured, and easy to understand?",
            weight=0.25,
        ),
        RubricCriterion(
            name="completeness",
            description="Does the output cover all aspects required by the task?",
            weight=0.15,
        ),
    ])


RUBRIC_PRESET_6DIM = RubricModel(criteria=[
    RubricCriterion(name="Impact",        description="How materially the output advances the user's goal.", weight=1.0),
    RubricCriterion(name="Depth",         description="Technical depth and rigor; surface vs structural reasoning.", weight=1.0),
    RubricCriterion(name="Usability",     description="How directly actionable the output is for an engineer.", weight=1.0),
    RubricCriterion(name="Creativity",    description="Novelty in approach beyond the obvious solution.", weight=1.0),
    RubricCriterion(name="Demo-Ceiling",  description="How compelling this would be in a 3-minute live demo.", weight=1.0),
    RubricCriterion(name="Feasibility",   description="Realistic to implement within session/budget constraints.", weight=1.0),
])
