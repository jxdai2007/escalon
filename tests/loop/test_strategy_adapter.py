"""Adapter that calls existing strategies via gamma.strategies.base.get(). Spec §3."""

from __future__ import annotations

import pytest

from gamma.agents.base import AgentSpec, Block
from gamma.api.models import StrategyPick
from gamma.loop.config import AgentVersion
from gamma.loop.errors import BuildError
from gamma.loop.strategy_adapter import apply_strategy


def _agent() -> AgentVersion:
    spec = AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )
    return AgentVersion(id="v0", spec=spec, score=0.0, layer=0)


@pytest.mark.asyncio
async def test_unknown_strategy_raises_build_error():
    pick = StrategyPick(strategy="not-a-real-strategy", target="b0",
                        expected_gain=0.0, rationale="r")
    with pytest.raises(BuildError) as excinfo:
        await apply_strategy(agent=_agent(), pick=pick, failure_examples=[], rubric={})
    assert excinfo.value.reason == "invalid_target"


@pytest.mark.asyncio
async def test_adapter_calls_registered_strategy(monkeypatch):
    """Registered stub strategy is invoked and result is wrapped as AgentVersion."""
    # Register a throwaway stub strategy
    from gamma.strategies.base import register

    @register("test-stub-strategy")
    async def _stub(spec, target, failures):
        return spec.with_block(target, prompt=spec.blocks[0].prompt + "!")

    pick = StrategyPick(strategy="test-stub-strategy", target="b0",
                        expected_gain=0.05, rationale="r")
    variant = await apply_strategy(
        agent=_agent(), pick=pick, failure_examples=[], rubric={},
    )
    assert isinstance(variant, AgentVersion)
    assert variant.id != "v0"
    assert variant.spec.blocks[0].prompt == "p!"


@pytest.mark.asyncio
async def test_strategy_exception_wrapped_as_build_error(monkeypatch):
    from gamma.strategies.base import register

    @register("boom-strategy")
    async def _boom(spec, target, failures):
        raise RuntimeError("intentional boom")

    pick = StrategyPick(strategy="boom-strategy", target="b0",
                        expected_gain=0.0, rationale="r")
    with pytest.raises(BuildError) as excinfo:
        await apply_strategy(agent=_agent(), pick=pick, failure_examples=[], rubric={})
    assert excinfo.value.reason == "execution_failed"
