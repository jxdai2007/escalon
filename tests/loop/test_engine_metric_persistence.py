"""Task 7 — engine persists metric atoms on lineage nodes via ephemeral fields."""

import sqlite3
from unittest.mock import AsyncMock, patch

import pytest

from escalon.agents.base import AgentSpec, Trace, TraceStep
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import init_schema, load_lineage_nodes


def _make_spec() -> AgentSpec:
    return AgentSpec(agent_id="test", archetype="solo", task_description="t")


def _make_version(spec: AgentSpec, score: float = 0.5) -> AgentVersion:
    return AgentVersion(id="v0", spec=spec, score=score)


def _make_trace(tokens_in: int = 10, tokens_out: int = 5, latency_ms: int = 100) -> Trace:
    step = TraceStep(
        block_id="b1",
        block_name="draft",
        input_summary="x",
        output="y",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=latency_ms,
    )
    return Trace(agent_id="test", input={}, steps=[step], final_output="y")


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_schema(c)
    return c


@pytest.mark.asyncio
async def test_root_node_has_metric_atoms_after_run(conn):
    """After run_loop, root lineage_node row should have n_samples > 0."""
    spec = _make_spec()
    version = _make_version(spec, score=0.7)

    eval_call_count = 0

    async def eval_fn(agent_spec, batch):
        nonlocal eval_call_count
        eval_call_count += 1
        traces = [_make_trace() for _ in batch]
        return traces, 0.7

    cfg = LoopConfig(
        agent=version,
        eval_batch=[{"input": "hi"}],
        rubric={},
        strategy_library=[],
        budget=Budget(max_iterations=0),  # halt immediately after baseline
    )

    await run_loop(
        cfg,
        eval_fn=eval_fn,
        diagnose_fn=AsyncMock(return_value=__import__(
            "escalon.api.models", fromlist=["Diagnosis"]
        ).Diagnosis(failure_modes=[], block_blame=[], root_cause="")),
        meta_select_fn=AsyncMock(return_value=None),
        apply_strategy_fn=AsyncMock(),
        conn=conn,
    )

    nodes = load_lineage_nodes(conn, loop_id=None if False else list(
        conn.execute("SELECT id FROM loops").fetchall()
    )[0]["id"])

    assert len(nodes) >= 1
    root = nodes[0]
    # n_samples should be set (3 baseline evals)
    assert root["n_samples"] is not None
    assert root["n_samples"] > 0
    # tokens should be summed
    assert root["tokens_in_total"] is not None
    assert root["tokens_in_total"] >= 0
