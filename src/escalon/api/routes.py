"""FastAPI routes for the escalon HTTP API. Wired to real pipeline.

State is in-memory; single-process; no locking needed (hackathon scope).
Handlers raise appropriate HTTP errors when preconditions are unmet.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from ..agents.humor_captioner import build_spec as build_humor_spec
from ..agents.humor_captioner import load_batch as load_humor
from ..agents.multi_agent_coder import build_spec as build_coder_spec
from ..agents.multi_agent_coder import load_batch as load_coder
from ..agents.react_rag import build_spec as build_rag_spec
from ..agents.react_rag import load_batch as load_rag
from ..eval.rubric import FALLBACK_RUBRICS
from ..introspect.introspector import introspect
from ..introspect.rules import infer_task_properties
from ..introspect.selector import select_strategies as _select_strategies
from ..orchestrator.runner import run_baseline as _run_baseline
from ..orchestrator.runner import run_optimization as _run_optimization
from ..orchestrator.scores import score_ground_truth, score_via_rubric
from .models import (
    ArchProfile,
    BaselineRequest,
    BaselineResponse,
    BaselineSample,
    BlockBlame,
    Diagnosis,
    FailureMode,
    OptimizationWinner,
    RegisterAgentRequest,
    RegisterAgentResponse,
    ResultResponse,
    SelectStrategiesResponse,
    StrategyRunResult,
)

router = APIRouter(prefix="/api")

# ---------------------------------------------------------------------------
# Module-level state — one dict per registered agent, keyed by agent_id (uuid4)
# ---------------------------------------------------------------------------
_AGENT_STATE: dict[str, dict[str, Any]] = {}

# ---------------------------------------------------------------------------
# Known agent builders
# ---------------------------------------------------------------------------
_AGENT_BUILDERS = {
    "humor": build_humor_spec,
    "coder": build_coder_spec,
    "rag": build_rag_spec,
}

# Data file paths resolved relative to the package tree (repo-root/data/).
_DATA_ROOT = Path(__file__).resolve().parents[4] / "data"

_DATA_FILES = {
    "humor": _DATA_ROOT / "humor_nyer.jsonl",
    "coder": _DATA_ROOT / "humaneval.jsonl",
    "rag": _DATA_ROOT / "hotpotqa.jsonl",
}

_LOAD_BATCH = {
    "humor": load_humor,
    "coder": load_coder,
    "rag": load_rag,
}

# ---------------------------------------------------------------------------
# Stub diagnoses (pending SBC classifier — gap #6 in tracker)
# ---------------------------------------------------------------------------
_STUB_DIAGNOSES: dict[str, Diagnosis] = {
    "humor": Diagnosis(
        failure_modes=[
            FailureMode(
                component="captioner",
                symptom="RF-13 Anchoring bias",
                severity="medium",
                evidence=["first-idea fixation"],
            ),
            FailureMode(
                component="captioner",
                symptom="RF-08 Evidential insufficiency",
                severity="low",
                evidence=["no critique loop"],
            ),
        ],
        block_blame=[BlockBlame(block_id="captioner", rank_share=1.0)],
        root_cause="single-block agent, no critique or aggregation (stub)",
    ),
    "coder": Diagnosis(
        failure_modes=[
            FailureMode(
                component="coder",
                symptom="RF-15 Internal contradiction",
                severity="medium",
                evidence=["plan vs code mismatch"],
            ),
            FailureMode(
                component="planner",
                symptom="RF-13 Anchoring bias",
                severity="low",
                evidence=["over-committed early"],
            ),
        ],
        block_blame=[
            BlockBlame(block_id="coder", rank_share=0.6),
            BlockBlame(block_id="planner", rank_share=0.25),
            BlockBlame(block_id="tester", rank_share=0.15),
        ],
        root_cause="coder block carries most blame (stub)",
    ),
    "rag": Diagnosis(
        failure_modes=[
            FailureMode(
                component="retrieval",
                symptom="RF-01 Fabricated evidence",
                severity="medium",
                evidence=["distractor paragraphs"],
            ),
            FailureMode(
                component="planner",
                symptom="RF-12 Repetition/stalling",
                severity="low",
                evidence=["redundant searches"],
            ),
        ],
        block_blame=[BlockBlame(block_id="react_agent", rank_share=1.0)],
        root_cause="retrieval noise flooding context (stub)",
    ),
}

# Task-property flags per rubric_key
_TASK_PROPS_FLAGS: dict[str, dict[str, bool]] = {
    "humor": {"has_ground_truth": False, "has_multi_hop": False},
    "coder": {"has_ground_truth": True, "has_multi_hop": False},
    "rag": {"has_ground_truth": True, "has_multi_hop": True},
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_rubric_key(code: str | None, spec_dict: dict[str, Any] | None) -> str | None:
    """Extract agent identifier string from request fields."""
    if code:
        return code.strip().lower()
    if spec_dict:
        raw = spec_dict.get("agent_id", "")
        if isinstance(raw, str):
            return raw.strip().lower()
    return None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/agents", response_model=RegisterAgentResponse, summary="Register an agent")
async def register_agent(req: RegisterAgentRequest) -> RegisterAgentResponse:
    """Register a known agent by id, introspect its architecture, and return the profile.

    For v0, only the three reference agents (humor / coder / rag) are supported.
    """
    rubric_key = _resolve_rubric_key(req.code, req.spec)
    if rubric_key not in _AGENT_BUILDERS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unknown agent_id {rubric_key!r}. "
                f"Supported: {sorted(_AGENT_BUILDERS.keys())}"
            ),
        )

    spec = _AGENT_BUILDERS[rubric_key]()
    # Stamp rubric_key into meta so downstream handlers can look it up.
    spec.meta["rubric_key"] = rubric_key

    arch_profile: ArchProfile = await introspect(spec)

    agent_id = str(uuid.uuid4())
    _AGENT_STATE[agent_id] = {
        "spec": spec,
        "arch_profile": arch_profile,
        "rubric_key": rubric_key,
        "baseline": None,
        "diagnosis": None,
        "picks": None,
        "outcome": None,
    }

    return RegisterAgentResponse(
        agent_id=agent_id,
        archetype=arch_profile.archetype,
        arch_profile=arch_profile,
    )


@router.post(
    "/agents/{agent_id}/baseline",
    response_model=BaselineResponse,
    summary="Run baseline eval",
)
async def baseline(agent_id: str, req: BaselineRequest) -> BaselineResponse:
    if agent_id not in _AGENT_STATE:
        raise HTTPException(status_code=404, detail=f"agent_id {agent_id!r} not found")

    state = _AGENT_STATE[agent_id]
    spec = state["spec"]
    rubric_key: str = state["rubric_key"]

    num_samples = max(1, min(req.num_samples, 20))

    rows = _LOAD_BATCH[rubric_key](_DATA_FILES[rubric_key])[:num_samples]

    rubric = FALLBACK_RUBRICS[rubric_key]
    if rubric_key == "humor":
        score_fn = score_via_rubric(rubric)
    else:
        score_fn = score_ground_truth

    baseline_run = await _run_baseline(spec, rows, score_fn=score_fn)

    state["baseline"] = baseline_run

    samples = [
        BaselineSample(
            input=str(t.input),
            output=t.final_output[:500],
            score=s,
            trace=[{"block_id": step.block_id, "output": step.output[:200]}
                   for step in t.steps],
        )
        for t, s in zip(baseline_run.traces[:5], baseline_run.scores[:5])
    ]

    return BaselineResponse(
        rubric=rubric,
        baseline_score=baseline_run.mean_score,
        per_criterion={"mean": baseline_run.mean_score},
        samples=samples,
    )


@router.post(
    "/agents/{agent_id}/diagnose",
    response_model=Diagnosis,
    summary="Run failure-mode diagnosis",
)
async def diagnose(agent_id: str) -> Diagnosis:
    """Return a stub Diagnosis for the agent.

    NOTE: This is stubbed pending SBC classifier integration (gap #6 in tracker).
    The stub is derived from the rubric_key and matches the patterns used in
    scripts/tier2_smoke.py. A full implementation would run the SBC classifier
    over the baseline traces to attribute blame.
    """
    if agent_id not in _AGENT_STATE:
        raise HTTPException(status_code=404, detail=f"agent_id {agent_id!r} not found")

    state = _AGENT_STATE[agent_id]
    rubric_key: str = state["rubric_key"]
    diagnosis = _STUB_DIAGNOSES[rubric_key]
    state["diagnosis"] = diagnosis
    return diagnosis


@router.post(
    "/agents/{agent_id}/select-strategies",
    response_model=SelectStrategiesResponse,
    summary="Meta-selector pick",
)
async def select_strategies(agent_id: str) -> SelectStrategiesResponse:
    if agent_id not in _AGENT_STATE:
        raise HTTPException(status_code=404, detail=f"agent_id {agent_id!r} not found")

    state = _AGENT_STATE[agent_id]
    if state["baseline"] is None or state["diagnosis"] is None:
        raise HTTPException(
            status_code=409,
            detail="baseline and diagnosis must be run before select-strategies",
        )

    arch: ArchProfile = state["arch_profile"]
    diagnosis: Diagnosis = state["diagnosis"]
    rubric_key: str = state["rubric_key"]
    spec = state["spec"]
    flags = _TASK_PROPS_FLAGS[rubric_key]

    task_props = infer_task_properties(
        task_description=spec.task_description,
        archetype=arch.archetype,
        num_blocks=arch.num_blocks,
        has_ground_truth=flags["has_ground_truth"],
        has_multi_hop=flags["has_multi_hop"],
    )

    response: SelectStrategiesResponse = await _select_strategies(
        arch=arch,
        diagnosis=diagnosis,
        rubric=FALLBACK_RUBRICS[rubric_key],
        task_properties=task_props,
        max_picks=3,
    )

    state["picks"] = response.picks
    return response


@router.post("/agents/{agent_id}/optimize", summary="SSE stream of optimization events")
async def optimize(agent_id: str) -> EventSourceResponse:
    if agent_id not in _AGENT_STATE:
        raise HTTPException(status_code=404, detail=f"agent_id {agent_id!r} not found")

    state = _AGENT_STATE[agent_id]
    if state["baseline"] is None:
        raise HTTPException(status_code=409, detail="baseline must be run before optimize")
    if state["picks"] is None:
        raise HTTPException(status_code=409, detail="select-strategies must be run before optimize")

    spec = state["spec"]
    picks = state["picks"]
    rubric_key: str = state["rubric_key"]
    rubric = FALLBACK_RUBRICS[rubric_key]

    rows = _LOAD_BATCH[rubric_key](_DATA_FILES[rubric_key])[:20]

    if rubric_key == "humor":
        score_fn = score_via_rubric(rubric)
    else:
        score_fn = score_ground_truth

    async def _stream() -> AsyncIterator[dict[str, str]]:
        # Emit strategy_start for each pick upfront.
        for pick in picks:
            yield {
                "event": "strategy_start",
                "data": json.dumps({"strategy": pick.strategy, "target": pick.target}),
            }
        await asyncio.sleep(0)

        # Run full optimization.
        outcome = await _run_optimization(spec, picks, rows, score_fn=score_fn)

        # Store outcome in state.
        _AGENT_STATE[agent_id]["outcome"] = outcome

        # Emit strategy_done for each variant.
        for variant in outcome.variants:
            yield {
                "event": "strategy_done",
                "data": json.dumps({
                    "strategy": variant.pick.strategy,
                    "target": variant.pick.target,
                    "mean_score": variant.mean_score,
                    "delta": variant.delta,
                    "error": variant.error,
                }),
            }

        # Emit winner or no_improvement.
        if outcome.winner is not None:
            yield {
                "event": "winner",
                "data": json.dumps({
                    "strategy": outcome.winner.pick.strategy,
                    "target": outcome.winner.pick.target,
                    "final_score": outcome.winner.mean_score,
                    "delta": outcome.winner.delta,
                }),
            }
        else:
            yield {
                "event": "no_improvement",
                "data": json.dumps({"status": outcome.status}),
            }

    return EventSourceResponse(_stream())


@router.get(
    "/agents/{agent_id}/result",
    response_model=ResultResponse,
    summary="Final optimization report",
)
async def get_result(agent_id: str) -> ResultResponse:
    if agent_id not in _AGENT_STATE:
        raise HTTPException(status_code=404, detail=f"agent_id {agent_id!r} not found")

    state = _AGENT_STATE[agent_id]
    outcome = state.get("outcome")
    if outcome is None:
        raise HTTPException(
            status_code=404,
            detail="optimization has not been run yet for this agent",
        )

    winner: OptimizationWinner | None = None
    if outcome.winner is not None:
        w = outcome.winner
        winner = OptimizationWinner(
            strategy=w.pick.strategy,
            target=w.pick.target,
            final_score=w.mean_score,
            delta=w.delta,
            improved_agent_code=None,
        )

    all_runs = [
        StrategyRunResult(
            strategy=v.pick.strategy,
            target=v.pick.target,
            final_score=v.mean_score,
            delta=v.delta,
        )
        for v in outcome.variants
    ]

    return ResultResponse(
        baseline_score=outcome.baseline.mean_score,
        winner=winner,
        all_runs=all_runs,
        trace_log_url=None,
    )
