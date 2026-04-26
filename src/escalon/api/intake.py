"""FastAPI router for /api/intake -- inference endpoints used by the wizard."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body
from pydantic import BaseModel, Field

from ..intake.spec_inference import infer_spec_and_rubric
from escalon.bakeoff.intent_expander import (
    DEFAULT_N_TASKS,
    expand_intent_to_tasks,
)

router = APIRouter(prefix="/api/intake", tags=["intake"])


class InferRequest(BaseModel):
    description: str = Field(..., description="user's free-text description of the agent")
    values_text: str | None = Field(None, description="V-A: free-text 'what do you value?'")
    good_examples: list[str] | None = None
    bad_examples: list[str] | None = None


class InferResponse(BaseModel):
    spec: dict[str, Any]
    rubric: dict[str, Any]
    calibration_seed_intermediates: list[dict[str, Any]]
    warnings: list[str]


@router.post("/infer", response_model=InferResponse)
async def post_infer(req: InferRequest = Body(...)) -> InferResponse:
    payload = await infer_spec_and_rubric(
        description=req.description,
        values_text=req.values_text,
        good_examples=req.good_examples,
        bad_examples=req.bad_examples,
    )
    return InferResponse(
        spec=payload.spec,
        rubric=payload.rubric,
        calibration_seed_intermediates=payload.calibration_seed_intermediates,
        warnings=payload.warnings,
    )


class ExpandTasksRequest(BaseModel):
    description: str = Field(..., description="user's free-text description")
    values_text: str | None = Field(None, description="optional V-A values")
    n: int | None = Field(None, description="task count; defaults to expander DEFAULT_N_TASKS")


class ExpandTasksResponse(BaseModel):
    tasks: list[dict]  # serialized BakeoffTask via .model_dump()


@router.post("/expand-tasks", response_model=ExpandTasksResponse)
async def post_expand_tasks(req: ExpandTasksRequest = Body(...)) -> ExpandTasksResponse:
    """Transient task expansion — does NOT persist a bake-off.

    Used by the T1.2 (intent, compare) wizard preview to surface LLM-proposed
    tasks the user can accept/reject before the final bake-off submission.
    """
    n = req.n if req.n is not None else DEFAULT_N_TASKS
    tasks = await expand_intent_to_tasks(
        description=req.description,
        values_text=req.values_text,
        n=n,
    )
    return ExpandTasksResponse(tasks=[t.model_dump() for t in tasks])
