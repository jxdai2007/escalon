"""D2 discovery orchestrator + authority scoring. Phase 9.

Public surface:
  score_authority(finding, *, current_year=None) -> AuthorityScore
  async discover(...)  # orchestrator — Task 9

Spec §4.10. Triggers: every Nth layer (auto-inject atomic/composed) and at
plateau (user-gated).
"""

from __future__ import annotations

import asyncio as _asyncio
import datetime
import json as _json
from collections.abc import Callable
from typing import Any, Protocol, Union
from uuid import uuid4

from ..api.models import AuthorityScore, Diagnosis, DiscoveryFinding, StrategyProposal
from ..tools import (
    CodeHit, PaperHit, PaperMeta, WebHit,
    arxiv_search, fetch_url, github_code_search, paper_metadata, web_search,
)

Finding = Union[WebHit, PaperHit, PaperMeta, CodeHit]

_TOP_CONFS = ("neurips", "nips", "icml", "iclr", "acl", "emnlp", "naacl",
              "aaai", "ijcai", "cvpr", "iccv", "eccv", "kdd", "sigir", "www")
_WORKSHOPS = ("workshop", "tutorial")
_PREPRINTS = ("arxiv", "preprint")
_BLOG_HINTS = ("medium.com", "substack.com", "blog.", "blogspot.")


def _venue_tier(venue: str | None, url: str | None = None) -> tuple[float, str]:
    if venue:
        v = venue.lower()
        if any(c in v for c in _TOP_CONFS):
            return 1.0, "top_conf"
        if any(w in v for w in _WORKSHOPS):
            return 0.6, "workshop"
        if any(p in v for p in _PREPRINTS):
            return 0.4, "preprint"
    if url:
        u = url.lower()
        if any(b in u for b in _BLOG_HINTS):
            return 0.2, "blog"
    return 0.3, "unknown"


def score_authority(finding: Finding, *, current_year: int | None = None) -> AuthorityScore:
    """Pure authority calculation. Spec §4.10.

    Formula:
      citations = min(citation_count / 100, 1.0)
      venue = {top_conf:1.0, workshop:0.6, preprint:0.4, blog:0.2, unknown:0.3}
      recency = 0.5 ** ((current_year - year) / 5.0)  -> 5y half-life, clamped [0,1]
      code = 1.0 if has_code else 0.5
      authority = 0.35*citations + 0.30*venue + 0.20*recency + 0.15*code -> [0,1]
    """
    cy = current_year or datetime.datetime.now(datetime.UTC).year

    citation_count = 0
    year: int | None = None
    venue: str | None = None
    url: str | None = None
    has_code = False

    if isinstance(finding, PaperHit):  # PaperMeta is a PaperHit subclass
        citation_count = finding.citation_count
        year = finding.year
        venue = finding.venue
        has_code = bool(finding.open_access_pdf) or (
            isinstance(finding, PaperMeta) and finding.has_papers_with_code
        )
    elif isinstance(finding, WebHit):
        url = finding.url
    elif isinstance(finding, CodeHit):
        url = finding.url
        has_code = True

    citations_score = min(citation_count / 100.0, 1.0)
    venue_score, venue_tier_name = _venue_tier(venue, url)
    if year is not None:
        recency_score = 0.5 ** ((cy - year) / 5.0)
        recency_score = max(0.0, min(1.0, recency_score))
    else:
        recency_score = 0.5
    code_score = 1.0 if has_code else 0.5

    raw = (0.35 * citations_score + 0.30 * venue_score
           + 0.20 * recency_score + 0.15 * code_score)
    score = max(0.0, min(1.0, raw))

    return AuthorityScore(
        score=score,
        components={
            "citations": citations_score, "venue": venue_score,
            "recency": recency_score, "code": code_score,
        },
        components_meta={
            "citation_count": citation_count, "venue_tier": venue_tier_name,
            "year": year, "has_code": has_code,
        },
    )


class _LLMProtocol(Protocol):
    async def chat(
        self,
        *,
        system: str,
        messages: list[dict],
        json_mode: bool = False,
    ) -> str: ...


_QUERY_PROMPT = """You are picking 2-3 web/paper/code search queries to find research \
techniques that mitigate the diagnosed failure mode. Each query should be 4-8 words, \
specific enough to surface real papers (not blog posts) but not so specific they \
return zero results. Reply ONLY with JSON: {"queries": ["q1", "q2", "q3"]}."""

_TRANSLATOR_PROMPT = """You are translating a research finding into an actionable \
StrategyProposal for an autoresearch loop. The strategy library has these atomic \
strategies available: prompt_rewrite, critic_insert, self_consistency, self_refine, \
context_compress. A 'composed' proposal chains atomics. A 'novel-code' proposal \
requires writing new strategy code (deferred — flag it but it won't be auto-injected).

Reply ONLY with JSON matching:
{"name": "<short_snake_case>", "description": "<one paragraph>", \
"source_urls": ["<url>"], "estimated_effort": "atomic|composed|novel-code", \
"pseudocode": "<for atomic/composed: how to express in the existing strategy library; \
for novel-code: high-level algorithm>"}"""


def _dedupe_top_k(findings: list, k: int) -> list:
    """Sort by authority desc, dedupe by source_url, take top k."""
    findings = sorted(findings, key=lambda f: f.authority.score, reverse=True)
    seen: set[str] = set()
    out = []
    for f in findings:
        if f.source_url in seen:
            continue
        seen.add(f.source_url)
        out.append(f)
        if len(out) >= k:
            break
    return out


def _to_finding(raw: object, query: str) -> DiscoveryFinding:
    """Build a DiscoveryFinding from a tool result."""
    fid = uuid4().hex
    if isinstance(raw, WebHit):
        return DiscoveryFinding(
            finding_id=fid, query=query, title=raw.title,
            source_url=raw.url, excerpt=raw.snippet,
            authority=score_authority(raw), raw_kind="web",
        )
    if isinstance(raw, (PaperHit, PaperMeta)):
        return DiscoveryFinding(
            finding_id=fid, query=query, title=raw.title,
            source_url=(raw.open_access_pdf or f"https://www.semanticscholar.org/paper/{raw.paper_id}"),
            excerpt=(raw.abstract or "")[:600],
            authority=score_authority(raw), raw_kind="paper",
        )
    if isinstance(raw, CodeHit):
        return DiscoveryFinding(
            finding_id=fid, query=query, title=f"{raw.repo_full_name} :: {raw.path}",
            source_url=raw.url, excerpt=raw.fragment[:600],
            authority=score_authority(raw), raw_kind="code",
        )
    raise TypeError(f"unknown finding type: {type(raw).__name__}")


async def _propose_queries(
    diagnosis: Diagnosis,
    archetype: str,
    task_description: str,
    llm: _LLMProtocol,
) -> list[str]:
    user = (
        f"DIAGNOSIS: {diagnosis.root_cause}\n"
        f"FAILURE MODES: {[fm.symptom for fm in diagnosis.failure_modes]}\n"
        f"ARCHETYPE: {archetype}\n"
        f"TASK: {task_description}"
    )
    raw = await llm.chat(
        system=_QUERY_PROMPT,
        messages=[{"role": "user", "content": user}],
        json_mode=True,
    )
    try:
        data = _json.loads(raw)
    except _json.JSONDecodeError:
        return []
    qs = data.get("queries") or []
    if not isinstance(qs, list):
        return []
    return [q for q in qs if isinstance(q, str) and q.strip()][:3]


async def _translate_to_proposal(
    finding: DiscoveryFinding,
    diagnosis: Diagnosis,
    archetype: str,
    prior_proposals: list[StrategyProposal],
    llm: _LLMProtocol,
) -> StrategyProposal | None:
    user = (
        f"FINDING TITLE: {finding.title}\n"
        f"SOURCE: {finding.source_url}\n"
        f"EXCERPT: {finding.excerpt}\n"
        f"AUTHORITY: {finding.authority.score:.2f}\n"
        f"DIAGNOSIS: {diagnosis.root_cause}\n"
        f"ARCHETYPE: {archetype}\n"
        f"PRIOR PROPOSALS (avoid duplicates): {[p.name for p in prior_proposals]}"
    )
    raw = await llm.chat(
        system=_TRANSLATOR_PROMPT,
        messages=[{"role": "user", "content": user}],
        json_mode=True,
    )
    try:
        data = _json.loads(raw)
    except _json.JSONDecodeError:
        return None
    name = data.get("name") or "unnamed"
    description = data.get("description") or ""
    effort = data.get("estimated_effort") or "novel-code"
    if effort not in {"atomic", "composed", "novel-code"}:
        effort = "novel-code"
    pseudocode = data.get("pseudocode") or ""
    sources = data.get("source_urls") or [finding.source_url]
    if not isinstance(sources, list):
        sources = [str(sources)]
    return StrategyProposal(
        proposal_id=uuid4().hex,
        name=name,
        description=description,
        source_urls=[str(u) for u in sources][:5],
        authority_score=finding.authority.score,
        estimated_effort=effort,
        pseudocode=pseudocode,
        status="pending",
    )


async def discover(
    *,
    diagnosis: Diagnosis,
    archetype: str,
    task_description: str,
    prior_proposals: list[StrategyProposal] | None = None,
    llm_client: _LLMProtocol | None = None,
    max_findings: int = 3,
    trigger: str = "nth_layer",
    emit: Callable[[str, dict], None] | None = None,
) -> list[StrategyProposal]:
    """Run one D2 discovery cycle. Spec §4.10."""
    if llm_client is None:
        # Lazy import — only when not unit-testing.
        from ..eval.client import LLMClient
        from ..config import DISCOVERY_TRANSLATOR_MODEL
        llm_client = LLMClient.from_spec(DISCOVERY_TRANSLATOR_MODEL)
    prior_proposals = prior_proposals or []

    queries = await _propose_queries(diagnosis, archetype, task_description, llm_client)
    if not queries:
        if emit:
            emit("discovery_started", {"queries": [], "trigger": trigger})
            emit("discovery_completed", {"n_findings": 0, "n_proposals": 0,
                                         "reason": "no_queries"})
        return []

    if emit:
        emit("discovery_started", {"queries": queries, "trigger": trigger})

    findings: list = []
    for q in queries:
        web_hits, paper_hits, code_hits = await _asyncio.gather(
            web_search(q, n=3),
            arxiv_search(q, n=3),
            github_code_search(q, n=3),
        )
        for raw in (*web_hits, *paper_hits, *code_hits):
            try:
                f = _to_finding(raw, query=q)
            except Exception:  # noqa: BLE001
                continue
            findings.append(f)
            if emit:
                emit("discovery_finding", f.model_dump())

    top = _dedupe_top_k(findings, k=max_findings)

    proposals: list[StrategyProposal] = []
    for f in top:
        prop = await _translate_to_proposal(
            f, diagnosis, archetype, prior_proposals, llm_client,
        )
        if prop is not None:
            proposals.append(prop)

    if emit:
        emit("discovery_completed", {
            "n_findings": len(findings),
            "n_proposals": len(proposals),
            "trigger": trigger,
        })

    return proposals
