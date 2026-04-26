"""Tests for escalon HTTP API routes.

Monkeypatches introspect, run_baseline, run_optimization, and select_strategies
so no real LLM calls are made.

Test cases:
  (a) POST /api/agents with spec={"agent_id":"humor"} → 200 + archetype=solo
  (b) POST /api/agents with unknown agent_id → 400
  (c) POST /api/agents/bad-id/baseline → 404
  (d) GET /api/agents/any/result without optimization → 404
  (e) GET /api/healthz → 200
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from escalon.agents.base import AgentSpec, Trace, TraceStep
from escalon.agents.humor_captioner import load_batch as load_humor
from escalon.api import routes as _routes_module
from escalon.api.models import (
    ArchProfile,
    BlockBlame,
    Diagnosis,
    FailureMode,
    SelectStrategiesResponse,
    StrategyPick,
)
from escalon.api.routes import router
from escalon.orchestrator.runner import BaselineRun, OptimizationOutcome, VariantRun

# ---------------------------------------------------------------------------
# App fixture
# ---------------------------------------------------------------------------

app = FastAPI()
app.include_router(router)

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Autouse fixture: clear global state between tests
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clear_agent_state():
    """Reset in-memory state so tests are isolated."""
    _routes_module._AGENT_STATE.clear()
    yield
    _routes_module._AGENT_STATE.clear()


# ---------------------------------------------------------------------------
# Canned objects
# ---------------------------------------------------------------------------

def _make_arch_profile() -> ArchProfile:
    return ArchProfile(
        archetype="solo",
        num_blocks=1,
        num_tools=0,
        max_context_len=0,
        uses_memory=False,
        uses_retrieval=False,
        avg_tokens_per_run=0,
        avg_turns=1,
    )


def _make_trace(agent_id: str = "humor") -> Trace:
    return Trace(
        agent_id=agent_id,
        input={},
        steps=[TraceStep(block_id="captioner", block_name="captioner",
                         input_summary="scene", output="a witty caption")],
        final_output="a witty caption",
        passed=None,
        score=0.7,
    )


def _make_baseline_run(spec: AgentSpec | None = None) -> BaselineRun:
    from escalon.agents.humor_captioner import build_spec
    sp = spec or build_spec()
    trace = _make_trace(sp.agent_id)
    return BaselineRun(spec=sp, traces=[trace], scores=[0.7], mean_score=0.7)


def _make_pick() -> StrategyPick:
    return StrategyPick(
        strategy="critic-insert",
        target="captioner",
        expected_gain=0.1,
        rationale="test pick",
    )


def _make_variant_run(baseline: BaselineRun) -> VariantRun:
    return VariantRun(
        pick=_make_pick(),
        spec=baseline.spec,
        traces=[_make_trace()],
        scores=[0.75],
        mean_score=0.75,
        delta=0.05,
    )


def _make_outcome(baseline: BaselineRun) -> OptimizationOutcome:
    variant = _make_variant_run(baseline)
    return OptimizationOutcome(
        baseline=baseline,
        variants=[variant],
        winner=variant,
        status="improved",
    )


def _make_diagnosis() -> Diagnosis:
    return Diagnosis(
        failure_modes=[
            FailureMode(component="captioner", symptom="RF-13 Anchoring bias",
                        severity="medium", evidence=[])
        ],
        block_blame=[BlockBlame(block_id="captioner", rank_share=1.0)],
        root_cause="stub",
    )


# ---------------------------------------------------------------------------
# (e) Healthz
# ---------------------------------------------------------------------------

def test_healthz():
    resp = client.get("/api/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# (a) Register humor agent → 200 + archetype=solo
# ---------------------------------------------------------------------------

@patch("escalon.api.routes.introspect", new_callable=AsyncMock)
def test_register_humor_agent(mock_introspect):
    mock_introspect.return_value = _make_arch_profile()

    resp = client.post(
        "/api/agents",
        json={"task_description": "write humor", "example_inputs": [], "spec": {"agent_id": "humor"}},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["archetype"] == "solo"
    assert "agent_id" in data
    assert data["arch_profile"]["archetype"] == "solo"


# ---------------------------------------------------------------------------
# (b) Unknown agent_id → 400
# ---------------------------------------------------------------------------

def test_register_unknown_agent_returns_400():
    resp = client.post(
        "/api/agents",
        json={"task_description": "do something", "example_inputs": [],
              "spec": {"agent_id": "nonexistent_agent_xyz"}},
    )
    assert resp.status_code == 400


def test_register_unknown_agent_via_code_returns_400():
    resp = client.post(
        "/api/agents",
        json={"code": "unknown_xyz", "task_description": "do something", "example_inputs": []},
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# (c) Baseline on unknown agent_id → 404
# ---------------------------------------------------------------------------

def test_baseline_unknown_agent_returns_404():
    resp = client.post(
        "/api/agents/bad-id/baseline",
        json={"num_samples": 5},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# (d) GET /result without optimization → 404
# ---------------------------------------------------------------------------

def test_result_without_optimization_returns_404():
    resp = client.get("/api/agents/any-agent-id/result")
    assert resp.status_code == 404


def test_result_registered_agent_without_optimization_returns_404():
    """Even a registered agent without optimization outcome returns 404."""
    with patch("escalon.api.routes.introspect", new_callable=AsyncMock) as mock_introspect:
        mock_introspect.return_value = _make_arch_profile()
        reg_resp = client.post(
            "/api/agents",
            json={"task_description": "write humor", "example_inputs": [],
                  "spec": {"agent_id": "humor"}},
        )
    assert reg_resp.status_code == 200
    agent_id = reg_resp.json()["agent_id"]

    resp = client.get(f"/api/agents/{agent_id}/result")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Additional: diagnose unknown agent → 404
# ---------------------------------------------------------------------------

def test_diagnose_unknown_agent_returns_404():
    resp = client.post("/api/agents/nonexistent/diagnose")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Additional: select-strategies without baseline → 409
# ---------------------------------------------------------------------------

@patch("escalon.api.routes.introspect", new_callable=AsyncMock)
def test_select_strategies_without_baseline_returns_409(mock_introspect):
    mock_introspect.return_value = _make_arch_profile()
    reg_resp = client.post(
        "/api/agents",
        json={"task_description": "write humor", "example_inputs": [],
              "spec": {"agent_id": "humor"}},
    )
    assert reg_resp.status_code == 200
    agent_id = reg_resp.json()["agent_id"]

    resp = client.post(f"/api/agents/{agent_id}/select-strategies")
    assert resp.status_code == 409


# ---------------------------------------------------------------------------
# Additional: full diagnose + select-strategies happy path (all mocked)
# ---------------------------------------------------------------------------

@patch("escalon.api.routes._run_baseline", new_callable=AsyncMock)
@patch("escalon.api.routes._select_strategies", new_callable=AsyncMock)
@patch("escalon.api.routes.introspect", new_callable=AsyncMock)
def test_select_strategies_happy_path(mock_introspect, mock_select, mock_baseline):
    mock_introspect.return_value = _make_arch_profile()

    # Register
    reg_resp = client.post(
        "/api/agents",
        json={"task_description": "write humor", "example_inputs": [],
              "spec": {"agent_id": "humor"}},
    )
    assert reg_resp.status_code == 200
    agent_id = reg_resp.json()["agent_id"]

    # Baseline — patch load_humor too so no file I/O
    from escalon.agents.humor_captioner import build_spec
    sp = build_spec()
    mock_baseline.return_value = _make_baseline_run(sp)

    _routes_module._LOAD_BATCH["humor"] = lambda _path: [{"canny": "test scene"}]
    try:
        baseline_resp = client.post(f"/api/agents/{agent_id}/baseline", json={"num_samples": 1})
    finally:
        _routes_module._LOAD_BATCH["humor"] = load_humor
    assert baseline_resp.status_code == 200

    # Diagnose
    diag_resp = client.post(f"/api/agents/{agent_id}/diagnose")
    assert diag_resp.status_code == 200

    # Select strategies
    mock_select.return_value = SelectStrategiesResponse(
        picks=[_make_pick()],
        selector_reasoning="test reasoning",
    )
    sel_resp = client.post(f"/api/agents/{agent_id}/select-strategies")
    assert sel_resp.status_code == 200
    data = sel_resp.json()
    assert len(data["picks"]) == 1
    assert data["picks"][0]["strategy"] == "critic-insert"
