"""FastAPI router for /api/intake -- inference endpoints used by the wizard."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Body, HTTPException
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from ..intake.spec_inference import infer_rubric_v2, infer_spec_and_rubric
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


class InferRubricV2Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: Literal["describe", "task_list", "codebase"] = Field(
        ...,
        description="source of the rubric inference context",
    )
    description: str | None = Field(None, description="optional free-text description of the agent or task")
    values_text: str | None = Field(None, description="optional values or priorities")
    tasks: list[dict[str, Any]] | None = Field(
        default=None,
        validation_alias=AliasChoices("task_list", "tasks"),
        serialization_alias="tasks",
        description="optional task-list source payload",
    )
    repo_url: str | None = Field(None, description="optional repository URL for codebase-backed inference")
    repo_path: str | None = Field(None, description="optional local repository path for codebase-backed inference")

    @model_validator(mode="after")
    def validate_task_list(self) -> InferRubricV2Request:
        if self.source == "task_list" and not self.tasks:
            raise ValueError("task_list must include at least one task")
        return self


class InferRubricV2Response(BaseModel):
    task_family: str
    rubric: dict[str, Any]
    calibration: list[dict[str, Any]]
    provenance: dict[str, Any]
    warnings: list[str]


@router.post("/infer-rubric-v2", response_model=InferRubricV2Response)
async def post_infer_rubric_v2(
    req: InferRubricV2Request = Body(...),
) -> InferRubricV2Response:
    try:
        payload = await infer_rubric_v2(req.model_dump(by_alias=False, exclude_none=True))
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="LLM timeout") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return InferRubricV2Response(**payload)
