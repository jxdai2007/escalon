from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator

from escalon.api.models import Rubric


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
    # Metric atoms
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    model_cost_usd: float = 0.0
    cap_hit_pct: float = 0.0
    score_per_1k_tok: float = 0.0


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
    budget_per_item_tokens: int = 2048


BakeoffSource = Literal["codebase", "task_list", "intent", "agent_spec"]


class BakeoffCreateRequest(BaseModel):
    """Body for POST /api/bakeoffs.

    Three source modes (spec §4.12):
      - "codebase": repo_url XOR repo_path required; tasks proposed by LLM
        from repo files (existing flow).
      - "task_list": user supplies `tasks` directly; bake-off lands at
        status="ready" synchronously.
      - "intent": user supplies `description` (+ optional values_text); LLM
        expands to tasks in a background task; status flips ready when done.

    `source` defaults to "codebase" if omitted AND repo_url/repo_path is set
    (back-compat for the legacy /bakeoff/new wizard). Otherwise required.
    """

    source: BakeoffSource | None = None
    repo_url: str | None = None
    repo_path: str | None = None
    tasks: list[BakeoffTask] | None = None
    description: str | None = None
    spec_json_content: str | None = None
    values_text: str | None = None
    models: list[str]
    evaluator: str | dict = "rubric"
    max_tasks: int = 30
    budget_per_item_tokens: int = 2048

    @model_validator(mode="after")
    def _validate_source_fields(self) -> "BakeoffCreateRequest":
        # Back-compat: source omitted + repo present => default to codebase.
        if self.source is None:
            if self.repo_url or self.repo_path:
                self.source = "codebase"
            else:
                raise ValueError(
                    "source is required when no repo_url/repo_path is given"
                )
        if self.source == "codebase":
            if not (self.repo_url or self.repo_path):
                raise ValueError("source=codebase requires repo_url or repo_path")
        elif self.source == "task_list":
            if not self.tasks:
                raise ValueError("source=task_list requires tasks (non-empty list)")
        elif self.source == "intent":
            if not self.description:
                raise ValueError("source=intent requires description")
        elif self.source == "agent_spec":
            if not self.spec_json_content:
                raise ValueError("source=agent_spec requires spec_json_content")
            try:
                parsed = json.loads(self.spec_json_content)
            except Exception:
                raise ValueError("spec_json_content must be valid JSON")
            if not isinstance(parsed.get("blocks"), list) or len(parsed["blocks"]) == 0:
                raise ValueError("spec_json_content.blocks must be a non-empty array")
            if not parsed.get("task_description"):
                raise ValueError("spec_json_content.task_description is required")
        return self
