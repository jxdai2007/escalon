"""POST /api/loops/{loop_id}/export — handoff zip download."""
from __future__ import annotations

import io
import json
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from escalon.loop.storage import (
    init_schema,
    insert_lineage_node,
    insert_loop,
    insert_rubric_version,
)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    db = tmp_path / "loops.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return db


@pytest.fixture
def client(db_path):
    from escalon.api.main import app
    return TestClient(app)


@pytest.fixture
def loop_with_winner(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    spec = {
        "agent_id": "humor_v3",
        "archetype": "solo",
        "task_description": "write dark-humor jokes",
        "blocks": [{
            "id": "draft", "name": "draft",
            "prompt": "Topic: {input}\nWrite a joke.",
            "model": "anthropic/claude-haiku-4-5",
            "max_tokens": 256, "temperature": 0.7, "meta": {},
        }],
        "tools": [],
        "meta": {},
    }
    rubric = {"criteria": [{"name": "humor", "weight": 1.0, "description": "is it funny"}]}
    calibration = [{"input": "cats", "ideal": "joke about cats"}]
    insert_loop(
        conn,
        loop_id="loop-zip",
        agent_id="humor_v3",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
        agent_spec_json=json.dumps(spec),
        rubric_json=json.dumps(rubric),
        calibration_set_json=json.dumps(calibration),
    )
    insert_rubric_version(
        conn,
        version_id="rv-1",
        loop_id="loop-zip",
        parent_version_id=None,
        layer_introduced=0,
        criteria_json=json.dumps(rubric["criteria"]),
        generated_from="seed",
        council_drift_summary_json=None,
    )
    insert_lineage_node(
        conn,
        loop_id="loop-zip",
        node_id="node-base",
        parent_id=None,
        version_json="{}",
        score=0.55,
        delta_from_parent=0.0,
        strategy=None,
        target=None,
        rationale=None,
        source=None,
        failure_reason=None,
        accepted=1,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
    )
    insert_lineage_node(
        conn,
        loop_id="loop-zip",
        node_id="node-best",
        parent_id="node-base",
        version_json="{}",
        score=0.696,
        delta_from_parent=0.146,
        strategy="prompt_rewrite",
        target="draft",
        rationale="darker punchlines, tighter setups",
        source=None,
        failure_reason=None,
        accepted=1,
        layer=1,
        diff_json="{}",
        per_criterion_json=json.dumps({"humor": 0.7}),
    )
    conn.close()
    return "loop-zip"


def _open_zip(content: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(content))


def test_export_zip_returns_attachment(client: TestClient, loop_with_winner):
    res = client.post(f"/api/loops/{loop_with_winner}/export")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    cd = res.headers.get("content-disposition", "")
    assert "attachment" in cd
    assert "escalon-" in cd
    assert ".zip" in cd


def test_export_zip_contains_all_files(client: TestClient, loop_with_winner):
    res = client.post(f"/api/loops/{loop_with_winner}/export")
    assert res.status_code == 200
    zf = _open_zip(res.content)
    names = set(zf.namelist())
    expected = {
        "README.md",
        "agent_spec.json",
        "winning_prompts.json",
        "lineage.json",
        "judge_votes.json",
        "rubric.json",
        "calibration.json",
        "invoke.py",
    }
    assert expected.issubset(names), f"missing: {expected - names}"


def test_export_zip_payloads_are_well_formed(client: TestClient, loop_with_winner):
    res = client.post(f"/api/loops/{loop_with_winner}/export")
    zf = _open_zip(res.content)

    spec = json.loads(zf.read("agent_spec.json"))
    assert spec["agent_id"] == "humor_v3"
    assert isinstance(spec["blocks"], list)

    lineage = json.loads(zf.read("lineage.json"))
    ids = {n["id"] for n in lineage}
    assert {"node-base", "node-best"} <= ids

    votes = json.loads(zf.read("judge_votes.json"))
    assert votes == {"humor": 0.7}  # winner's per_criterion_json

    rubric = json.loads(zf.read("rubric.json"))
    assert "criteria" in rubric

    cal = json.loads(zf.read("calibration.json"))
    assert isinstance(cal, list) and cal[0]["input"] == "cats"

    prompts = json.loads(zf.read("winning_prompts.json"))
    assert "draft" in prompts and "{input}" in prompts["draft"]

    invoke = zf.read("invoke.py").decode()
    assert "SPEC = {" in invoke
    assert "async def run" in invoke
    compile(invoke, "invoke.py", "exec")  # valid python

    readme = zf.read("README.md").decode()
    assert "agent_spec.json" in readme
    assert "how to invoke" in readme.lower()


def test_export_zip_404_when_loop_missing(client: TestClient):
    res = client.post("/api/loops/no-such/export")
    assert res.status_code == 404


def test_export_zip_404_when_no_spec(client: TestClient, db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(
        conn,
        loop_id="loop-no-spec",
        agent_id="x",
        mode="optimize",
        budget_json="{}",
        continues_from_loop_id=None,
        agent_spec_json=None,
    )
    conn.close()
    res = client.post("/api/loops/loop-no-spec/export")
    assert res.status_code == 404
