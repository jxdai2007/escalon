from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field

from gamma.api.models import Rubric


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BakeoffTask(BaseModel):
    id: str
    title: str
    task_type: str
    input: str
    ideal_output: str | None = None
    ideal_output_source: Literal["user", "llm"]
    rubric: Rubric
    source_files: list[str] = Field(default_factory=list)
    accepted: bool = True


class BakeoffResult(BaseModel):
    bakeoff_id: str
    task_id: str
    model: str
    score: float
    per_criterion: dict[str, float] = Field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0
    output: str = ""
    eval_metadata: dict[str, Any] = Field(default_factory=dict)
    completed_at: datetime | None = None


class Bakeoff(BaseModel):
    id: str
    created_at: datetime = Field(default_factory=_utcnow)
    completed_at: datetime | None = None
    repo_url: str | None = None
    repo_path: str | None = None
    models: list[str] = Field(default_factory=list)
    evaluator: str | dict = "rubric"
    tasks: list[BakeoffTask] = Field(default_factory=list)
    status: Literal["proposing", "ready", "running", "complete", "halted", "error"] = "proposing"
    progress: dict = Field(default_factory=dict)
    error: str | None = None


class BakeoffCreateRequest(BaseModel):
    repo_url: str | None = None
    repo_path: str | None = None
    models: list[str]
    evaluator: str | dict = "rubric"
    max_tasks: int = 30
