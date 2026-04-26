"""Tests for /api/datasets/match endpoint. Spec §7.2."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_match_humaneval_from_code_keywords(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Solve Python HumanEval coding problems"})
    assert resp.status_code == 200
    matches = resp.json()["matches"]
    assert len(matches) >= 1
    assert matches[0]["dataset_id"] == "humaneval"


def test_match_hotpotqa_from_multi_hop_keywords(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Multi-hop factoid question answering"})
    matches = resp.json()["matches"]
    assert any(m["dataset_id"] == "hotpotqa" for m in matches)


def test_match_empty_when_no_signal(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Generate unique creative fantasy character backstories"})
    matches = resp.json()["matches"]
    assert matches == []


def test_match_response_shape(client):
    resp = client.get("/api/datasets/match", params={"task": "humor captions"})
    for m in resp.json()["matches"]:
        assert "dataset_id" in m
        assert "name" in m
        assert "source" in m
        assert "n_samples" in m
        assert "confidence" in m
