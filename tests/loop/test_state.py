"""Tests for LoopState. Spec §6.1."""

from __future__ import annotations

import pytest

from escalon.loop.state import LoopState, measure_noise_floor


def test_loop_state_defaults():
    s = LoopState(loop_id="L1")
    assert s.iter_n == 0
    assert s.plateau_counter == 0
    assert s.total_cost == 0.0
    assert s.halt_requested is False
    assert s.elapsed() >= 0.0


@pytest.mark.asyncio
async def test_measure_noise_floor_returns_mean_and_sigma():
    call_count = {"n": 0}

    async def eval_once() -> float:
        call_count["n"] += 1
        return 0.50 + 0.01 * (call_count["n"] % 3 - 1)   # 0.49, 0.50, 0.51

    mean_val, sigma = await measure_noise_floor(eval_once, runs=3)
    assert 0.49 <= mean_val <= 0.51
    assert sigma > 0


@pytest.mark.asyncio
async def test_measure_noise_floor_default_3_runs():
    calls = 0

    async def eval_once() -> float:
        nonlocal calls
        calls += 1
        return 0.5

    await measure_noise_floor(eval_once)
    assert calls == 3
