"""Tests for canonical form. Spec §6.6."""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Block
from escalon.loop.canonical import canonical_form


def _spec(prompt: str = "be funny", model: str = "m") -> AgentSpec:
    return AgentSpec(
        agent_id="a", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="cap", prompt=prompt, model=model)],
    )


def test_identical_specs_have_identical_canonical_form():
    assert canonical_form(_spec()) == canonical_form(_spec())


def test_different_prompt_changes_canonical_form():
    assert canonical_form(_spec("A")) != canonical_form(_spec("B"))


def test_whitespace_normalized_in_prompt():
    assert canonical_form(_spec("  be  funny  ")) == canonical_form(_spec("be funny"))


def test_block_order_matters():
    a = AgentSpec(
        agent_id="x", archetype="solo", task_description="t",
        blocks=[
            Block(id="b0", name="n", prompt="p1", model="m"),
            Block(id="b1", name="n", prompt="p2", model="m"),
        ],
    )
    b = AgentSpec(
        agent_id="x", archetype="solo", task_description="t",
        blocks=[
            Block(id="b1", name="n", prompt="p2", model="m"),
            Block(id="b0", name="n", prompt="p1", model="m"),
        ],
    )
    assert canonical_form(a) != canonical_form(b)
