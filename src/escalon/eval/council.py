from __future__ import annotations

import random
from dataclasses import dataclass

from pydantic import BaseModel, Field

from escalon.eval.personas import load_personas


DEFAULT_ROSTER = [
    "deepseek/deepseek-chat-v3.1",
    "moonshotai/kimi-k2-0905",
    "meta-llama/llama-3.3-70b-instruct",
    "meta-llama/llama-3.1-8b-instruct",
    "google/gemini-2.0-flash-lite-001",
    "mistralai/ministral-3b-2512",
    "mistralai/mistral-nemo",
    "mistralai/mistral-small-3.2-24b-instruct",
    "anthropic/claude-haiku-4.5",
    "openai/gpt-4o-mini",
]


class CouncilConfig(BaseModel):
    roster: list[str] = Field(default_factory=lambda: list(DEFAULT_ROSTER))
    personas_per_model: int = 3
    seats: int | None = None
    quorum_threshold: float = 0.7
    concurrency: int = 12
    seed: int = 0
    max_cost_usd: float = 0.10


@dataclass(frozen=True)
class Seat:
    model: str
    persona: str


def assign_seats(cfg: CouncilConfig) -> list[Seat]:
    personas = load_personas()
    rng = random.Random(cfg.seed)

    pool: list[Seat] = []
    for model in cfg.roster:
        chosen = rng.sample(personas, k=min(cfg.personas_per_model, len(personas)))
        for p in chosen:
            pool.append(Seat(model=model, persona=p.name))

    if cfg.seats is None:
        return pool

    if cfg.seats >= len(pool):
        return pool
    return rng.sample(pool, k=cfg.seats)


import json
import re


@dataclass
class SeatResult:
    seat: Seat
    score: float
    justification: str
    tokens_in: int
    tokens_out: int
    per_criterion: dict[str, float] | None = None


_PERSONA_INDEX: dict[str, str] | None = None


def _persona_system(name: str) -> str:
    global _PERSONA_INDEX
    if _PERSONA_INDEX is None:
        _PERSONA_INDEX = {p.name: p.system for p in load_personas()}
    return _PERSONA_INDEX[name]


def _build_judge_prompt(
    trace_input: str,
    trace_output: str,
    rubric,
    ideal_output: str | None,
    calibration_set: list[dict] | None = None,
) -> str:
    # Section 1: Optional calibration anchors
    calibration_block = ""
    if calibration_set:
        anchor_lines = ["EXAMPLES ALREADY SCORED — use these as calibration anchors:\n"]
        for item in calibration_set[:8]:
            inp = item.get("input", "")
            out = item.get("output", "")
            scores = item.get("scores", {})
            scores_str = ", ".join(f"{k}={v}" for k, v in scores.items())
            anchor_lines.append(f"INPUT: {inp}\nOUTPUT: {out}\nSCORES: {scores_str}\n")
        calibration_block = "\n".join(anchor_lines) + "\n"

    # Section 2: Criteria description
    criteria_lines = "\n".join(
        f"- {c.name}: {c.description}" for c in rubric.criteria
    )

    # Section 3: JSON skeleton with criterion names
    criterion_names = [c.name for c in rubric.criteria]
    json_skeleton = "{" + ", ".join(f'"{n}": <int 1-5>' for n in criterion_names) + ', "justification": "<one short sentence>"}'

    ideal_block = f"\nReference ideal output:\n{ideal_output}\n" if ideal_output else ""

    return (
        "You are scoring an AI agent's output against a rubric.\n\n"
        f"{calibration_block}"
        f"TRACE INPUT:\n{trace_input}\n\n"
        f"TRACE OUTPUT:\n{trace_output}\n"
        f"{ideal_block}\n"
        f"Rubric criteria:\n{criteria_lines}\n\n"
        f"Score each criterion on a scale of 1 (worst) to 5 (best).\n"
        f"Return STRICT JSON: {json_skeleton}\n"
        "No prose outside the JSON."
    )


def _parse_seat_response(content: str) -> tuple[float, str, dict[str, float] | None] | None:
    """Parse a seat response.

    Returns (score, justification, per_criterion) where per_criterion is None for
    old-style single-score responses, or a dict of criterion scores for new-style
    per-criterion responses.
    """
    def _try_parse(obj: dict):
        justification = str(obj.get("justification", ""))
        # Old shape: {"score": float, "justification": "..."}
        if "score" in obj:
            try:
                return float(obj["score"]), justification, None
            except (TypeError, ValueError):
                pass
        # New per-criterion shape: {"clarity": 4, "brevity": 5, ..., "justification": "..."}
        # Per-criterion values stay on the 1-5 scale (consumed by per-criterion drift
        # detection + council histograms). The overall `score` is normalized to [0,1]
        # so downstream consumers like _EVAL_EPSILON in real_pipeline keep working.
        per_criterion = {
            k: float(v)
            for k, v in obj.items()
            if k != "justification" and isinstance(v, (int, float))
        }
        if per_criterion:
            mean_1_to_5 = sum(per_criterion.values()) / len(per_criterion)
            overall_0_to_1 = max(0.0, min(1.0, mean_1_to_5 / 5.0))
            return overall_0_to_1, justification, per_criterion
        return None

    try:
        obj = json.loads(content)
        result = _try_parse(obj)
        if result is not None:
            return result
    except (json.JSONDecodeError, TypeError):
        pass

    match = re.search(r"\{[^{}]*\}", content)
    if match:
        try:
            obj = json.loads(match.group(0))
            result = _try_parse(obj)
            if result is not None:
                return result
        except (json.JSONDecodeError, TypeError):
            pass
    return None


async def score_seat(
    *,
    seat: Seat,
    client,
    trace_input: str,
    trace_output: str,
    rubric,
    ideal_output: str | None,
    calibration_set: list[dict] | None = None,
) -> SeatResult | None:
    system = _persona_system(seat.persona)
    user = _build_judge_prompt(trace_input, trace_output, rubric, ideal_output, calibration_set=calibration_set)
    chat = await client.chat(
        model=seat.model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=256,
        temperature=0.0,
    )
    parsed = _parse_seat_response(chat.content)
    if parsed is None:
        return None
    score, justification, per_criterion = parsed
    # Clamp old-style 0-1 scores; leave per-criterion (1-5) scores unclamped.
    if per_criterion is None:
        score = max(0.0, min(1.0, score))
    return SeatResult(
        seat=seat,
        score=score,
        justification=justification,
        tokens_in=chat.tokens_in,
        tokens_out=chat.tokens_out,
        per_criterion=per_criterion,
    )


# === Runner & Aggregation (T12 + T13) ===

import asyncio
import statistics
from typing import Awaitable, Callable, Any


class QuorumFailed(Exception):
    pass


async def run_council(
    *,
    seats: list[Seat],
    score_fn: Callable[..., Awaitable["SeatResult | None"]],
    config: CouncilConfig,
    trace_input: str,
    trace_output: str,
    rubric,
    ideal_output: str | None,
    calibration_set: list[dict] | None = None,
) -> list[SeatResult]:
    sem = asyncio.Semaphore(config.concurrency)

    async def _one(seat: Seat) -> "SeatResult | None":
        async with sem:
            try:
                return await score_fn(
                    seat=seat,
                    trace_input=trace_input,
                    trace_output=trace_output,
                    rubric=rubric,
                    ideal_output=ideal_output,
                    calibration_set=calibration_set,
                )
            except Exception:
                return None

    raw = await asyncio.gather(*[_one(s) for s in seats])
    results = [r for r in raw if r is not None]

    ratio = len(results) / max(len(seats), 1)
    if ratio < config.quorum_threshold:
        raise QuorumFailed(
            f"only {len(results)}/{len(seats)} seats returned ({ratio:.0%}); "
            f"quorum threshold {config.quorum_threshold:.0%}"
        )
    return results


def aggregate_council(results: list[SeatResult], *, n_intended: int) -> dict[str, Any]:
    if not results:
        return {
            "n_returned": 0, "n_intended": n_intended,
            "mean": 0.0, "median": 0.0, "std": 0.0,
            "p10": 0.0, "p90": 0.0, "consensus": False,
            "outliers": [], "per_model_means": {}, "per_persona_means": {},
            "seats": [],
        }

    scores = [r.score for r in results]
    mean = statistics.fmean(scores)
    median = statistics.median(scores)
    std = statistics.pstdev(scores) if len(scores) > 1 else 0.0
    sorted_scores = sorted(scores)
    p10 = sorted_scores[int(0.10 * (len(sorted_scores) - 1))]
    p90 = sorted_scores[int(0.90 * (len(sorted_scores) - 1))]

    per_model: dict[str, list[float]] = {}
    per_persona: dict[str, list[float]] = {}
    for r in results:
        per_model.setdefault(r.seat.model, []).append(r.score)
        per_persona.setdefault(r.seat.persona, []).append(r.score)

    per_model_means = {k: statistics.fmean(v) for k, v in per_model.items()}
    per_persona_means = {k: statistics.fmean(v) for k, v in per_persona.items()}

    sorted_by_dist = sorted(results, key=lambda r: abs(r.score - median), reverse=True)
    outliers = [
        {
            "model": r.seat.model,
            "persona": r.seat.persona,
            "score": r.score,
            "justification": r.justification,
            "delta_from_median": r.score - median,
        }
        for r in sorted_by_dist[:3]
    ]

    # Compute per-criterion means when any seat has per-criterion data
    agg_per_criterion: dict[str, float] = {}
    pc_results = [r for r in results if r.per_criterion is not None]
    if pc_results:
        all_criteria: set[str] = set()
        for r in pc_results:
            all_criteria.update(r.per_criterion.keys())  # type: ignore[union-attr]
        for criterion in all_criteria:
            vals = [
                r.per_criterion[criterion]
                for r in pc_results
                if r.per_criterion is not None and criterion in r.per_criterion
            ]
            if vals:
                agg_per_criterion[criterion] = statistics.fmean(vals)

    result_dict: dict[str, Any] = {
        "n_returned": len(results),
        "n_intended": n_intended,
        "mean": mean,
        "median": median,
        "std": std,
        "p10": p10,
        "p90": p90,
        "consensus": std < 0.15,
        "outliers": outliers,
        "per_model_means": per_model_means,
        "per_persona_means": per_persona_means,
        "seats": [
            {"model": r.seat.model, "persona": r.seat.persona, "score": r.score, "justification": r.justification}
            for r in results
        ],
    }
    if agg_per_criterion:
        result_dict["per_criterion"] = agg_per_criterion
    return result_dict


# === CouncilEvaluator (T14) ===

import time
from escalon.eval.base import EvaluatorResult


class CouncilEvaluator:
    name = "council"

    def __init__(self, config: CouncilConfig, openrouter_client=None):
        self.config = config
        # Lazy-construct OpenRouterClient only if not provided to avoid requiring
        # OPENROUTER_API_KEY at import / test time.
        self._client = openrouter_client

    @property
    def client(self):
        if self._client is None:
            from escalon.eval.openrouter_client import OpenRouterClient
            self._client = OpenRouterClient()
        return self._client

    async def score(self, trace, rubric, ideal_output: str | None = None) -> EvaluatorResult:
        seats = assign_seats(self.config)

        # Pull calibration_set from trace metadata if available
        calibration_set: list[dict] | None = None
        meta = getattr(trace, "meta", None) or {}
        if isinstance(meta, dict):
            calibration_set = meta.get("calibration_set")

        async def _score(*, seat, trace_input, trace_output, rubric, ideal_output, calibration_set=calibration_set):
            return await score_seat(
                seat=seat,
                client=self.client,
                trace_input=trace_input,
                trace_output=trace_output,
                rubric=rubric,
                ideal_output=ideal_output,
                calibration_set=calibration_set,
            )

        start = time.perf_counter()
        try:
            results = await run_council(
                seats=seats,
                score_fn=_score,
                config=self.config,
                trace_input=getattr(trace, "input", ""),
                trace_output=getattr(trace, "output", ""),
                rubric=rubric,
                ideal_output=ideal_output,
                calibration_set=calibration_set,
            )
        except QuorumFailed as e:
            latency_ms = int((time.perf_counter() - start) * 1000)
            return EvaluatorResult(
                score=0.0,
                per_criterion={},
                metadata={"council": {"quorum_failed": True, "reason": str(e)}, "name": self.name},
                cost_usd=0.0,
                latency_ms=latency_ms,
            )

        latency_ms = int((time.perf_counter() - start) * 1000)
        agg = aggregate_council(results, n_intended=len(seats))

        cost_usd = 0.0  # rough placeholder; refine in Plan B
        # Use per-criterion means from aggregate when available; fall back to mean for each criterion
        agg_pc = agg.get("per_criterion", {})
        per_criterion = {c.name: agg_pc.get(c.name, agg["mean"]) for c in rubric.criteria}

        return EvaluatorResult(
            score=agg["mean"],
            per_criterion=per_criterion,
            metadata={"name": self.name, "council": agg},
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )
