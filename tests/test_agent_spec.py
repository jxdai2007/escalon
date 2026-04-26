"""Tests for escalon.agents.base.AgentSpec transforms (used by strategies)."""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Block, get_runner, register_runner


def _mk_spec() -> AgentSpec:
    return AgentSpec(
        agent_id="demo",
        archetype="multi-agent",
        task_description="t",
        blocks=[
            Block(id="a", name="a", prompt="P_A", model="m", max_tokens=100, temperature=0.0),
            Block(id="b", name="b", prompt="P_B", model="m", max_tokens=100, temperature=0.0),
            Block(id="c", name="c", prompt="P_C", model="m", max_tokens=100, temperature=0.0),
        ],
    )


def test_with_block_replaces_prompt_and_leaves_others() -> None:
    spec = _mk_spec()
    out = spec.with_block("b", prompt="NEW")
    ids = [b.id for b in out.blocks]
    prompts = {b.id: b.prompt for b in out.blocks}
    assert ids == ["a", "b", "c"]
    assert prompts == {"a": "P_A", "b": "NEW", "c": "P_C"}


def test_with_block_no_mutation_of_original() -> None:
    spec = _mk_spec()
    _ = spec.with_block("a", prompt="NEW")
    # Original spec unchanged
    assert spec.blocks[0].prompt == "P_A"


def test_with_block_unknown_id_returns_copy_unchanged() -> None:
    spec = _mk_spec()
    out = spec.with_block("zzz", prompt="NEW")
    assert [b.prompt for b in out.blocks] == ["P_A", "P_B", "P_C"]
    # still a distinct list instance
    assert out.blocks is not spec.blocks


def test_insert_after_positions_correctly() -> None:
    spec = _mk_spec()
    new = Block(id="a_critic", name="a_critic", prompt="C", model="m")
    out = spec.insert_after("a", new)
    assert [b.id for b in out.blocks] == ["a", "a_critic", "b", "c"]


def test_insert_before_positions_correctly() -> None:
    spec = _mk_spec()
    new = Block(id="pre_b", name="pre_b", prompt="C", model="m")
    out = spec.insert_before("b", new)
    assert [b.id for b in out.blocks] == ["a", "pre_b", "b", "c"]


def test_insert_after_missing_id_is_noop_but_returns_copy() -> None:
    spec = _mk_spec()
    new = Block(id="x", name="x", prompt="C", model="m")
    out = spec.insert_after("zzz", new)
    assert [b.id for b in out.blocks] == ["a", "b", "c"]
    assert out.blocks is not spec.blocks


def test_tools_and_meta_are_copied() -> None:
    spec = AgentSpec(
        agent_id="d", archetype="solo", task_description="t",
        blocks=[Block(id="x", name="x", prompt="p", model="m")],
        tools=["search"], meta={"key": "v"},
    )
    out = spec.with_block("x", prompt="P2")
    out.tools.append("lookup")
    out.meta["key2"] = "v2"
    # Original not mutated
    assert spec.tools == ["search"]
    assert "key2" not in spec.meta


# --- runner registry ---


def test_runner_registry_register_and_fetch() -> None:
    @register_runner("test_registry_agent")
    async def _fn(spec, input_row):  # noqa: ANN001
        return None

    # Ensure it's fetchable
    fn = get_runner("test_registry_agent")
    assert fn is _fn


def test_runner_registry_missing_raises() -> None:
    import pytest as _pt
    with _pt.raises(KeyError):
        get_runner("no-such-agent")
