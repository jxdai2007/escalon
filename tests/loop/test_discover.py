"""D2 orchestrator — Phase 9. Stubs tools + LLM via dependency injection.

Spec §4.10."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

import pytest

from escalon.api.models import (
    BlockBlame, Diagnosis, FailureMode, StrategyProposal,
)
from escalon.loop import discover as discover_mod
from escalon.tools import CodeHit, PaperHit, WebHit


@dataclass
class FakeLLM:
    """Two-stage stub: query proposer (call 1) + per-finding translator (calls 2..)."""
    queries: list[str]
    proposals: list[dict]
    _call_idx: int = 0

    async def chat(self, *, system: str, messages: list[dict], json_mode: bool = False) -> str:
        import json as _json
        self._call_idx += 1
        if self._call_idx == 1:
            return _json.dumps({"queries": self.queries})
        # Subsequent calls: each returns one proposal dict.
        idx = self._call_idx - 2
        return _json.dumps(self.proposals[idx])


@pytest.fixture()
def diag():
    return Diagnosis(
        failure_modes=[FailureMode(component="judge", symptom="Anchoring bias", severity="high")],
        block_blame=[BlockBlame(block_id="block0", rank_share=1.0)],
        root_cause="judges anchor on first calibration item",
    )


@pytest.mark.asyncio
async def test_discover_returns_proposals(monkeypatch, diag):
    # Stub the tools.
    async def fake_web_search(q, *, n=5):
        return [WebHit(title=f"hit-{q}", url="https://example.test/a", snippet="...")]

    async def fake_arxiv_search(q, *, n=5):
        return [PaperHit(paper_id="p1", title=f"paper-{q}", year=2024,
                         venue="NeurIPS", citation_count=100,
                         open_access_pdf="https://example.test/p.pdf")]

    async def fake_github_code_search(q, *, n=5):
        return []

    monkeypatch.setattr(discover_mod, "web_search", fake_web_search)
    monkeypatch.setattr(discover_mod, "arxiv_search", fake_arxiv_search)
    monkeypatch.setattr(discover_mod, "github_code_search", fake_github_code_search)

    fake_llm = FakeLLM(
        queries=["anchoring bias mitigation creative LLM", "calibration anchor design"],
        proposals=[
            {
                "name": "rotate_anchors",
                "description": "Shuffle calibration anchor order each judge call",
                "source_urls": ["https://example.test/p.pdf"],
                "estimated_effort": "atomic",
                "pseudocode": "anchors = shuffle(anchors)",
            },
            {
                "name": "anchor_diversity",
                "description": "Ensure anchors span the score range",
                "source_urls": ["https://example.test/a"],
                "estimated_effort": "composed",
                "pseudocode": "for s in score_range: pick_anchor_at(s)",
            },
            {
                "name": "anchor_diversity_v2",
                "description": "fallback variant",
                "source_urls": [],
                "estimated_effort": "atomic",
                "pseudocode": "...",
            },
        ],
    )

    proposals = await discover_mod.discover(
        diagnosis=diag,
        archetype="solo_creative",
        task_description="dark humor",
        prior_proposals=[],
        llm_client=fake_llm,
        max_findings=3,
    )
    assert len(proposals) <= 3
    assert all(isinstance(p, StrategyProposal) for p in proposals)
    names = {p.name for p in proposals}
    assert "rotate_anchors" in names


@pytest.mark.asyncio
async def test_discover_emits_event_lifecycle(monkeypatch, diag):
    """Confirms started -> finding(s) -> completed are emitted in order."""
    async def fw(q, *, n=5):
        return [WebHit(title="t", url="https://example.test/x", snippet="...")]

    async def fa(q, *, n=5):
        return []

    async def fg(q, *, n=5):
        return []

    monkeypatch.setattr(discover_mod, "web_search", fw)
    monkeypatch.setattr(discover_mod, "arxiv_search", fa)
    monkeypatch.setattr(discover_mod, "github_code_search", fg)

    events: list[tuple[str, dict]] = []

    def emit(kind: str, data: dict):
        events.append((kind, data))

    fake_llm = FakeLLM(
        queries=["q1"],
        proposals=[{
            "name": "s",
            "description": "d",
            "source_urls": [],
            "estimated_effort": "atomic",
            "pseudocode": "p",
        }],
    )

    await discover_mod.discover(
        diagnosis=diag, archetype="x", task_description="t",
        prior_proposals=[], llm_client=fake_llm, emit=emit,
    )
    kinds = [e[0] for e in events]
    assert kinds[0] == "discovery_started"
    assert "discovery_finding" in kinds
    assert kinds[-1] == "discovery_completed"


@pytest.mark.asyncio
async def test_discover_no_findings_returns_empty(monkeypatch, diag):
    async def empty(q, *, n=5):
        return []

    monkeypatch.setattr(discover_mod, "web_search", empty)
    monkeypatch.setattr(discover_mod, "arxiv_search", empty)
    monkeypatch.setattr(discover_mod, "github_code_search", empty)

    fake_llm = FakeLLM(queries=["x"], proposals=[])
    out = await discover_mod.discover(
        diagnosis=diag, archetype="x", task_description="t",
        prior_proposals=[], llm_client=fake_llm,
    )
    assert out == []


@pytest.mark.asyncio
async def test_discover_dedupes_by_source_url(monkeypatch, diag):
    async def fw(q, *, n=5):
        return [
            WebHit(title="A", url="https://example.test/x", snippet=""),
            WebHit(title="B", url="https://example.test/x", snippet=""),
            WebHit(title="C", url="https://example.test/y", snippet=""),
        ]

    async def empty(q, *, n=5):
        return []

    monkeypatch.setattr(discover_mod, "web_search", fw)
    monkeypatch.setattr(discover_mod, "arxiv_search", empty)
    monkeypatch.setattr(discover_mod, "github_code_search", empty)

    fake_llm = FakeLLM(queries=["q"], proposals=[
        {"name": "n1", "description": "d", "source_urls": [],
         "estimated_effort": "atomic", "pseudocode": "p"},
        {"name": "n2", "description": "d", "source_urls": [],
         "estimated_effort": "atomic", "pseudocode": "p"},
    ])

    proposals = await discover_mod.discover(
        diagnosis=diag, archetype="x", task_description="t",
        prior_proposals=[], llm_client=fake_llm, max_findings=3,
    )
    # Three raw findings, two unique URLs → at most 2 proposals.
    assert len(proposals) <= 2
