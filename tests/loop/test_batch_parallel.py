"""Tests for parallel batch eval in real_eval_fn (Phase 5b)."""
from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, patch

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.loop.cost_meter import CostMeter
from escalon.loop.real_pipeline import build_real_pipeline


def _spec():
    return AgentSpec(
        agent_id="solo_generic", archetype="solo",
        task_description="test",
        blocks=[Block(id="block0", name="g", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_batch_runs_in_parallel(monkeypatch):
    """A batch of 5 rows where each runner takes 0.1s should complete in <0.3s, not 0.5s."""
    monkeypatch.setenv("ESCALON_LLM_CONCURRENCY", "8")

    async def slow_runner(spec, row):
        await asyncio.sleep(0.1)
        return Trace(agent_id=spec.agent_id, input=row, final_output="x", score=0.5)

    pipeline = build_real_pipeline(
        agent_id="solo_generic",
        rubric_obj=None,
        cost_meter=CostMeter(),
    )

    with patch("escalon.loop.real_pipeline.get_runner",
               new=lambda agent_id: slow_runner):
        # Stub the rubric eval to be fast
        with patch("escalon.loop.real_pipeline.RubricEvaluator") as MockEval:
            instance = MockEval.return_value
            async def fake_eval(td, rubric, steps):
                # 0.05s per call — should also parallelize
                await asyncio.sleep(0.05)
                from types import SimpleNamespace
                return SimpleNamespace(total=4.0)
            instance.evaluate_trajectory = fake_eval

            with patch("escalon.loop.real_pipeline.generate_rubric_from_task",
                       new=AsyncMock(return_value=type("R", (), {"criteria": []})())):
                start = time.monotonic()
                traces, mean = await pipeline["eval_fn"](_spec(), [
                    {"input": f"row-{i}"} for i in range(5)
                ])
                elapsed = time.monotonic() - start

    # Sequential would be 5*0.1 + 5*0.05 = 0.75s. Parallel concurrency 8 should be ~0.15s.
    assert elapsed < 0.5, f"batch eval took {elapsed:.2f}s — expected parallel <0.5s"
    assert len(traces) == 5


@pytest.mark.asyncio
async def test_batch_concurrency_limit_respected(monkeypatch):
    """With concurrency=2, a batch of 6 takes 3 waves at 0.1s each = ~0.3s, not <0.15s."""
    monkeypatch.setenv("ESCALON_LLM_CONCURRENCY", "2")

    in_flight = 0
    max_in_flight = 0
    lock = asyncio.Lock()

    async def tracked_runner(spec, row):
        nonlocal in_flight, max_in_flight
        async with lock:
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.1)
        async with lock:
            in_flight -= 1
        return Trace(agent_id=spec.agent_id, input=row, final_output="x", score=0.5)

    pipeline = build_real_pipeline(
        agent_id="solo_generic", rubric_obj=None, cost_meter=CostMeter(),
    )

    with patch("escalon.loop.real_pipeline.get_runner",
               new=lambda agent_id: tracked_runner):
        with patch("escalon.loop.real_pipeline.RubricEvaluator") as MockEval:
            instance = MockEval.return_value
            async def fake_eval(td, rubric, steps):
                from types import SimpleNamespace
                return SimpleNamespace(total=4.0)
            instance.evaluate_trajectory = fake_eval

            with patch("escalon.loop.real_pipeline.generate_rubric_from_task",
                       new=AsyncMock(return_value=type("R", (), {"criteria": []})())):
                await pipeline["eval_fn"](_spec(), [
                    {"input": f"r{i}"} for i in range(6)
                ])

    assert max_in_flight <= 2, f"concurrency cap not respected — saw {max_in_flight} in flight"


@pytest.mark.asyncio
async def test_batch_handles_runner_exceptions(monkeypatch):
    """When some runner calls raise, the rest of the batch still produces traces with error meta."""
    monkeypatch.setenv("ESCALON_LLM_CONCURRENCY", "8")

    async def flaky_runner(spec, row):
        if row.get("input") == "row-2":
            raise RuntimeError("simulated failure")
        return Trace(agent_id=spec.agent_id, input=row, final_output="ok", score=0.7)

    pipeline = build_real_pipeline(
        agent_id="solo_generic", rubric_obj=None, cost_meter=CostMeter(),
    )

    with patch("escalon.loop.real_pipeline.get_runner",
               new=lambda agent_id: flaky_runner):
        with patch("escalon.loop.real_pipeline.RubricEvaluator") as MockEval:
            instance = MockEval.return_value
            async def fake_eval(td, rubric, steps):
                from types import SimpleNamespace
                return SimpleNamespace(total=4.0)
            instance.evaluate_trajectory = fake_eval

            with patch("escalon.loop.real_pipeline.generate_rubric_from_task",
                       new=AsyncMock(return_value=type("R", (), {"criteria": []})())):
                traces, _ = await pipeline["eval_fn"](_spec(), [
                    {"input": f"row-{i}"} for i in range(5)
                ])

    assert len(traces) == 5
    error_traces = [t for t in traces if t.meta.get("error")]
    assert len(error_traces) == 1
    assert "simulated failure" in error_traces[0].meta["error"]
