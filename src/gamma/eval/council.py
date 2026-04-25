from __future__ import annotations

import random
from dataclasses import dataclass

from pydantic import BaseModel, Field

from gamma.eval.personas import load_personas


DEFAULT_ROSTER = [
    "deepseek/deepseek-chat",
    "moonshotai/kimi-k2",
    "z-ai/glm-4.5-air",
    "qwen/qwen-2.5-7b-instruct",
    "google/gemini-flash-1.5-8b",
    "mistralai/ministral-3b",
    "meta-llama/llama-3.3-70b-instruct",
    "anthropic/claude-haiku",
    "openai/gpt-4o-mini",
    "01-ai/yi-large",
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
