from __future__ import annotations

import random
from dataclasses import dataclass

from pydantic import BaseModel, Field

from gamma.eval.personas import load_personas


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


_PERSONA_INDEX: dict[str, str] | None = None


def _persona_system(name: str) -> str:
    global _PERSONA_INDEX
    if _PERSONA_INDEX is None:
        _PERSONA_INDEX = {p.name: p.system for p in load_personas()}
    return _PERSONA_INDEX[name]


def _build_judge_prompt(trace_input: str, trace_output: str, rubric, ideal_output: str | None) -> str:
    criteria_lines = "\n".join(
        f"- {c.name} (weight {c.weight}): {c.description}" for c in rubric.criteria
    )
    ideal_block = f"\nReference ideal output:\n{ideal_output}\n" if ideal_output else ""
    return (
        "You are scoring an AI agent's output against a rubric.\n"
        f"\nTask input:\n{trace_input}\n"
        f"\nAgent output:\n{trace_output}\n"
        f"{ideal_block}"
        f"\nRubric criteria:\n{criteria_lines}\n"
        "\nReturn a JSON object with keys 'score' (float in [0, 1]) and 'justification' "
        "(one sentence). No prose outside the JSON."
    )


def _parse_seat_response(content: str) -> tuple[float, str] | None:
    try:
        obj = json.loads(content)
        return float(obj["score"]), str(obj.get("justification", ""))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        pass
    match = re.search(r"\{[^{}]*\}", content)
    if match:
        try:
            obj = json.loads(match.group(0))
            return float(obj["score"]), str(obj.get("justification", ""))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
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
) -> SeatResult | None:
    system = _persona_system(seat.persona)
    user = _build_judge_prompt(trace_input, trace_output, rubric, ideal_output)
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
    score, justification = parsed
    score = max(0.0, min(1.0, score))
    return SeatResult(
        seat=seat,
        score=score,
        justification=justification,
        tokens_in=chat.tokens_in,
        tokens_out=chat.tokens_out,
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

    return {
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


# === CouncilEvaluator (T14) ===

import time
from gamma.eval.base import EvaluatorResult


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
            from gamma.eval.openrouter_client import OpenRouterClient
            self._client = OpenRouterClient()
        return self._client

    async def score(self, trace, rubric, ideal_output: str | None = None) -> EvaluatorResult:
        seats = assign_seats(self.config)

        async def _score(*, seat, trace_input, trace_output, rubric, ideal_output):
            return await score_seat(
                seat=seat,
                client=self.client,
                trace_input=trace_input,
                trace_output=trace_output,
                rubric=rubric,
                ideal_output=ideal_output,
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
        per_criterion = {c.name: agg["mean"] for c in rubric.criteria}

        return EvaluatorResult(
            score=agg["mean"],
            per_criterion=per_criterion,
            metadata={"name": self.name, "council": agg},
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )
