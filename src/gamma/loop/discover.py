"""D2 discovery orchestrator + authority scoring. Phase 9.

Public surface:
  score_authority(finding, *, current_year=None) -> AuthorityScore
  async discover(...)  # placeholder — populated by Task 9

Spec §4.10. Triggers: every Nth layer (auto-inject atomic/composed) and at
plateau (user-gated).
"""

from __future__ import annotations

import datetime
from typing import Any, Union

from ..api.models import AuthorityScore, DiscoveryFinding, StrategyProposal
from ..tools import CodeHit, PaperHit, PaperMeta, WebHit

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


async def discover(*args: Any, **kwargs: Any) -> list[StrategyProposal]:  # placeholder
    raise NotImplementedError("Task 9")
