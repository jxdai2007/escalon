"""Tests for CostMeter. Spec §4."""

from __future__ import annotations

from escalon.loop.cost_meter import CostMeter


def test_record_accumulates_by_provider():
    cm = CostMeter()
    cm.record(provider="anthropic/claude-sonnet-4-5", tokens_in=1000, tokens_out=500)
    assert cm.total_usd > 0
    assert cm.by_provider["anthropic/claude-sonnet-4-5"]["calls"] == 1


def test_unknown_provider_uses_fallback_price():
    cm = CostMeter()
    cm.record(provider="unknown/model", tokens_in=1000, tokens_out=500)
    assert cm.total_usd > 0


def test_cost_per_iter_cap_detection():
    cm = CostMeter()
    cm.record(provider="anthropic/claude-sonnet-4-5", tokens_in=100_000, tokens_out=50_000)
    assert cm.total_usd > 0.2
