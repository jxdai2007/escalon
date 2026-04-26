"""Tests for ComposedPick + apply_composed adapter."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from escalon.agents.base import AgentSpec, Block
from escalon.api.models import AtomicMove, ComposedPick, StrategyPick


def test_atomic_move_construction():
    move = AtomicMove(strategy="prompt-rewrite", target="block0", hyperparams={"n": 3})
    assert move.strategy == "prompt-rewrite"
    assert move.target == "block0"
    assert move.hyperparams == {"n": 3}


def test_atomic_move_default_hyperparams_is_empty_dict():
    move = AtomicMove(strategy="critic-insert", target="block0")
    assert move.hyperparams == {}


def test_composed_pick_single_move_round_trip():
    pick = ComposedPick(
        plan=[AtomicMove(strategy="prompt-rewrite", target="block0")],
        composition_rationale="solo",
        expected_gain=0.05,
    )
    assert len(pick.plan) == 1
    assert pick.plan[0].strategy == "prompt-rewrite"


def test_composed_pick_chain():
    """Length>1 plan represents a strategy chain."""
    pick = ComposedPick(
        plan=[
            AtomicMove(strategy="critic-insert", target="block0"),
            AtomicMove(strategy="self-refine", target="block0",
                       hyperparams={"max_iters": 2}),
        ],
        composition_rationale="critic catches obvious failures, refine polishes the rest",
        expected_gain=0.1,
    )
    assert len(pick.plan) == 2


def test_composed_pick_from_strategy_pick_back_compat():
    """Helper to lift a legacy single StrategyPick into a length-1 ComposedPick."""
    from escalon.api.models import composed_from_strategy_pick

    sp = StrategyPick(
        strategy="prompt-rewrite", target="block0",
        expected_gain=0.05, rationale="test",
    )
    cp = composed_from_strategy_pick(sp)
    assert len(cp.plan) == 1
    assert cp.plan[0].strategy == "prompt-rewrite"
    assert cp.plan[0].target == "block0"
    assert cp.expected_gain == 0.05


@pytest.mark.asyncio
async def test_apply_composed_single_move():
    """Single-move plan == apply_strategy back-compat."""
    from escalon.loop.config import AgentVersion
    from escalon.loop.strategy_adapter import apply_composed

    spec = AgentSpec(
        agent_id="solo_generic", archetype="solo", task_description="t",
        blocks=[Block(id="block0", name="g", prompt="p", model="m")],
    )
    agent = AgentVersion(id="root", spec=spec, score=0.0, layer=0)
    pick = ComposedPick(
        plan=[AtomicMove(strategy="prompt-rewrite", target="block0")],
        composition_rationale="single",
        expected_gain=0.0,
    )

    async def fake_strategy_fn(spec_in, target, failure_examples):
        return spec_in.with_block(target, prompt=spec_in.blocks[0].prompt + "*")

    with patch("escalon.strategies.base.get",
               new=lambda name: fake_strategy_fn):
        new_agent = await apply_composed(
            agent=agent, pick=pick, failure_examples=[], rubric={},
        )
    assert new_agent.spec.blocks[0].prompt == "p*"


@pytest.mark.asyncio
async def test_apply_composed_chains_two_moves():
    """Chain: two moves should mutate spec sequentially."""
    from escalon.loop.config import AgentVersion
    from escalon.loop.strategy_adapter import apply_composed

    spec = AgentSpec(
        agent_id="solo_generic", archetype="solo", task_description="t",
        blocks=[Block(id="block0", name="g", prompt="p", model="m")],
    )
    agent = AgentVersion(id="root", spec=spec, score=0.0, layer=0)
    pick = ComposedPick(
        plan=[
            AtomicMove(strategy="prompt-rewrite", target="block0"),
            AtomicMove(strategy="prompt-rewrite", target="block0"),
        ],
        composition_rationale="rewrite twice",
        expected_gain=0.0,
    )

    async def fake_strategy_fn(spec_in, target, failure_examples):
        # Append a marker each call so we can confirm both moves ran
        return spec_in.with_block(
            target, prompt=spec_in.blocks[0].prompt + "*",
        )

    with patch("escalon.strategies.base.get",
               new=lambda name: fake_strategy_fn):
        new_agent = await apply_composed(
            agent=agent, pick=pick, failure_examples=[], rubric={},
        )
    # Two moves, two markers
    assert new_agent.spec.blocks[0].prompt == "p**"
