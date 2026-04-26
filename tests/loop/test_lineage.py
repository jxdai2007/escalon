"""Tests for LineageTree operations. Spec §2."""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.loop.config import AgentVersion
from escalon.loop.lineage import LineageTree


def _av(vid: str, score: float = 0.0, layer: int = 0) -> AgentVersion:
    spec = AgentSpec(
        agent_id="a", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )
    return AgentVersion(id=vid, spec=spec, score=score, layer=layer)


def test_tree_from_root_has_root_node_accepted():
    root = _av("v0", score=0.50, layer=0)
    tree = LineageTree.from_root(root, loop_id="L1")
    assert tree.root_id == "v0"
    assert tree.current_best_id == "v0"
    assert tree.accepted_spine == ["v0"]
    assert tree.nodes["v0"].accepted is True
    assert tree.nodes["v0"].layer == 0


def test_add_child_node_with_parent_link():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    parent = tree.nodes["v0"]
    child = tree.add(
        variant=_av("v1", score=0.55),
        parent=parent,
        score=0.55,
        traces=[],
        pick_strategy="prompt-rewrite",
        pick_target="b0",
        rationale="rw",
        source="auto",
        delta=0.05,
    )
    assert child.parent_id == "v0"
    assert child.accepted is False
    assert child.strategy == "prompt-rewrite"
    assert tree.nodes["v1"] is child


def test_advance_spine_on_accept():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    tree.add(variant=_av("v1", score=0.55), parent=tree.nodes["v0"], score=0.55,
             traces=[], pick_strategy="s", pick_target="b0",
             rationale="r", source="auto", delta=0.05)
    tree.advance_spine("v1")
    assert tree.accepted_spine == ["v0", "v1"]
    assert tree.current_best_id == "v1"
    assert tree.nodes["v1"].accepted is True


def test_failures_for_returns_only_rejects_on_parent():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    parent = tree.nodes["v0"]
    tree.add(variant=_av("v1"), parent=parent, score=0.49, traces=[],
             pick_strategy="s1", pick_target="b0", rationale="r",
             source="auto", delta=-0.01)
    tree.add(variant=_av("v2"), parent=parent, score=0.60, traces=[],
             pick_strategy="s2", pick_target="b0", rationale="r",
             source="auto", delta=0.10)
    tree.advance_spine("v2")
    fails = tree.failures_for(parent)
    assert len(fails) == 1
    assert fails[0].id == "v1"


def test_has_canonical_duplicate_detection():
    tree = LineageTree.from_root(_av("v0"), loop_id="L1")
    v1 = _av("v1")
    # Different id, identical spec → canonical_form matches root → duplicate
    assert tree.has_canonical(v1) is True


def test_worst_traces_of_returns_k_lowest_scored():
    tree = LineageTree.from_root(_av("v0"), loop_id="L1")
    traces = [
        Trace(agent_id="a", input={"i": i}, final_output=f"o{i}", score=float(i) / 10)
        for i in range(10)
    ]
    parent = tree.nodes["v0"]
    tree.attach_traces(parent.id, traces)
    worst = tree.worst_traces_of(parent, k=3)
    assert [t.input["i"] for t in worst] == [0, 1, 2]
