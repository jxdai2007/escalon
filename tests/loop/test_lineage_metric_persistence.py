"""Task 6 — LineageNode has metric fields; they round-trip through storage."""

import sqlite3

import pytest

from escalon.loop.lineage import LineageNode
from escalon.loop.storage import init_schema, insert_lineage_node, insert_loop, load_lineage_nodes


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_schema(c)
    return c


def test_lineage_node_has_metric_fields():
    from escalon.agents.base import AgentSpec
    from escalon.loop.config import AgentVersion
    av = AgentVersion(id="v0", spec=AgentSpec(agent_id="a", archetype="solo", task_description="t"), score=0.9)
    node = LineageNode(
        id="n0",
        version=av,
        score=0.9,
        tokens_in_total=100,
        tokens_out_total=50,
        reasoning_tokens_total=5,
        cost_usd=0.002,
        latency_ms_p50=150,
        latency_ms_p95=300,
        turns_avg=1.5,
        tool_turns_avg=0.2,
        n_samples=3,
        score_ci_low=0.8,
        score_ci_high=0.95,
        score_std=0.04,
    )
    assert node.tokens_in_total == 100
    assert node.cost_usd == pytest.approx(0.002)
    assert node.n_samples == 3


def test_lineage_node_metric_fields_default_none():
    from escalon.agents.base import AgentSpec
    from escalon.loop.config import AgentVersion
    av = AgentVersion(id="v1", spec=AgentSpec(agent_id="a", archetype="solo", task_description="t"), score=0.5)
    node = LineageNode(id="n1", version=av, score=0.5)
    assert node.tokens_in_total is None
    assert node.cost_usd is None
    assert node.n_samples is None


def test_metric_fields_round_trip_storage(conn):
    insert_loop(
        conn,
        loop_id="loop-rt",
        agent_id="a",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-rt",
        node_id="n-rt",
        parent_id=None,
        version_json="{}",
        score=0.75,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=True,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
        tokens_in_total=200,
        tokens_out_total=100,
        n_samples=5,
        cost_usd=0.003,
    )
    nodes = load_lineage_nodes(conn, loop_id="loop-rt")
    assert len(nodes) == 1
    row = nodes[0]
    assert row["tokens_in_total"] == 200
    assert row["n_samples"] == 5
    assert row["cost_usd"] == pytest.approx(0.003)
