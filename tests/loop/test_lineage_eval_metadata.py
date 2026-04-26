import json
import sqlite3
import pytest
from datetime import datetime, timezone
from escalon.loop.lineage import LineageNode
from escalon.loop.config import AgentVersion, AgentSpec


def _make_node(eval_metadata: dict | None = None) -> LineageNode:
    spec = AgentSpec(agent_id="test", archetype="solo", task_description="test task")
    version = AgentVersion(id="v1", spec=spec, score=0.7, layer=0)
    return LineageNode(
        id="n1",
        parent_id=None,
        version=version,
        score=0.7,
        ts=datetime.now(timezone.utc),
        eval_metadata=eval_metadata or {},
    )


def test_lineage_node_default_eval_metadata_is_empty_dict():
    node = _make_node()
    assert node.eval_metadata == {}


def test_lineage_node_accepts_eval_metadata_dict():
    node = _make_node({"council": {"mean": 0.7, "std": 0.1}})
    assert node.eval_metadata["council"]["mean"] == 0.7


def test_storage_roundtrip_preserves_eval_metadata(tmp_path):
    from escalon.loop.storage import init_schema, insert_loop, insert_lineage_node, load_lineage_nodes

    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    init_schema(conn)

    # Insert a loop first (loops table has FK constraint)
    insert_loop(
        conn,
        loop_id="L1",
        agent_id="test",
        mode="test",
        budget_json="{}",
        continues_from_loop_id=None,
    )

    node = _make_node({"council": {"mean": 0.7, "std": 0.1, "n": 30}})
    insert_lineage_node(
        conn,
        loop_id="L1",
        node_id=node.id,
        parent_id=node.parent_id,
        version_json=node.version.model_dump_json(),
        score=node.score,
        delta_from_parent=node.delta_from_parent,
        strategy=node.strategy or None,
        target=node.target or None,
        rationale=node.rationale or None,
        source=node.source or None,
        failure_reason=node.failure_reason,
        accepted=int(node.accepted),
        layer=node.layer,
        diff_json=json.dumps(node.diff_from_parent),
        per_criterion_json=json.dumps(node.per_criterion_scores),
        eval_metadata_json=json.dumps(node.eval_metadata),
    )
    conn.commit()

    rows = load_lineage_nodes(conn, loop_id="L1")
    conn.close()

    assert len(rows) == 1
    assert json.loads(rows[0]["eval_metadata_json"]) == {"council": {"mean": 0.7, "std": 0.1, "n": 30}}
