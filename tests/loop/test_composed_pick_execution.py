"""ComposedPick is routed through apply_composed (PAPA fix)."""
from __future__ import annotations
from unittest.mock import AsyncMock, patch

import pytest

from escalon.api.models import AtomicMove, ComposedPick


@pytest.mark.asyncio
async def test_real_apply_strategy_fn_routes_composed_to_apply_composed():
    """ComposedPick -> apply_composed; StrategyPick -> apply_strategy. Verifies dispatch."""
    from escalon.loop.real_pipeline import build_real_pipeline
    from escalon.loop.cost_meter import CostMeter

    cm = CostMeter()
    pipeline = build_real_pipeline(
        agent_id="solo_generic", rubric_obj=None, cost_meter=cm,
    )
    apply_strategy_fn = pipeline["apply_strategy_fn"]

    composed_pick = ComposedPick(
        plan=[
            AtomicMove(strategy="self-refine", target="block_0",
                       hyperparams={"max_iters": 2}),
            AtomicMove(strategy="critic-insert", target="block_0", hyperparams={}),
        ],
        composition_rationale="test",
    )

    fake_agent = type("FA", (), {"spec": None, "id": "v0"})()

    with patch("escalon.loop.real_pipeline.apply_strategy",
               AsyncMock(return_value="atomic_called")) as mock_atomic, \
         patch("escalon.loop.strategy_adapter.apply_composed",
               AsyncMock(return_value="composed_called")) as mock_composed:
        result = await apply_strategy_fn(fake_agent, composed_pick, [], None)

    mock_composed.assert_awaited_once()
    mock_atomic.assert_not_called()
    assert result == "composed_called"
