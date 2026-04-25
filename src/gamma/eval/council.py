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
