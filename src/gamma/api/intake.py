"""FastAPI router for /api/intake -- inference endpoints used by the wizard."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body
from pydantic import BaseModel, Field

from ..intake.spec_inference import infer_spec_and_rubric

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
