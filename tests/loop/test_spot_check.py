"""Tests for spot_check regression detection. Spec §6.5."""

from __future__ import annotations

import pytest

from escalon.loop.spot_check import spot_check_ok


@pytest.mark.asyncio
async def test_spot_check_passes_when_score_within_tolerance():
    async def eval_sample(sample: dict) -> float:
        return 0.70

    ok, msg = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is True
    assert msg == ""


@pytest.mark.asyncio
async def test_spot_check_flags_regression_when_below_2_sigma():
    async def eval_sample(sample: dict) -> float:
        return 0.40

    ok, msg = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is False
    assert "below" in msg.lower()


@pytest.mark.asyncio
async def test_spot_check_tolerates_within_2_sigma():
    async def eval_sample(sample: dict) -> float:
        return 0.67

    ok, _ = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is True
