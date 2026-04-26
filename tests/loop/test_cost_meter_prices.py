"""Cost meter pricing for agentic-selector models (Romeo fix)."""
from __future__ import annotations

import pytest

from escalon.loop.cost_meter import CostMeter, PRICES


def test_kimi_k2_0905_priced():
    cm = CostMeter()
    cost = cm.record(
        provider="openrouter/moonshotai/kimi-k2-0905",
        tokens_in=1_000_000, tokens_out=1_000_000,
    )
    # 0.40 + 2.00 = 2.40 per 2M tokens
    assert cost == pytest.approx(2.40, rel=1e-3)


def test_gpt55_priced():
    cm = CostMeter()
    cost = cm.record(
        provider="openrouter/openai/gpt-5.5",
        tokens_in=100_000, tokens_out=50_000,
    )
    # 0.5 + 1.5 = 2.0
    assert cost == pytest.approx(0.5 + 1.5, rel=1e-3)


def test_deepseek_v4_pro_priced():
    cm = CostMeter()
    cost = cm.record(
        provider="openrouter/deepseek/deepseek-v4-pro",
        tokens_in=1_000_000, tokens_out=1_000_000,
    )
    assert cost == pytest.approx(0.435 + 0.870, rel=1e-3)


def test_unknown_falls_back():
    cm = CostMeter()
    cost = cm.record(
        provider="openrouter/some/totally-made-up-model",
        tokens_in=1_000_000, tokens_out=1_000_000,
    )
    # Falls back to (1.0, 2.0) → 3.0
    assert cost == pytest.approx(3.0, rel=1e-3)


def test_legacy_anthropic_still_works():
    cm = CostMeter()
    cost = cm.record(
        provider="openrouter/anthropic/claude-sonnet-4-5",
        tokens_in=1_000_000, tokens_out=1_000_000,
    )
    assert cost == pytest.approx(3.0 + 15.0, rel=1e-3)


def test_total_accumulates():
    cm = CostMeter()
    cm.record(provider="openrouter/moonshotai/kimi-k2-0905",
              tokens_in=100_000, tokens_out=100_000)
    cm.record(provider="openrouter/openai/gpt-5.5",
              tokens_in=10_000, tokens_out=10_000)
    assert cm.total_usd > 0
