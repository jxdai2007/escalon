"""Authority scoring — pure function. Spec §4.10."""
from __future__ import annotations

import pytest

from escalon.loop.discover import score_authority
from escalon.tools import PaperHit, WebHit


def test_high_citation_recent_top_conf_scores_high():
    paper = PaperHit(
        paper_id="abc", title="t", year=2024, venue="NeurIPS",
        citation_count=200, open_access_pdf="https://x.test/p.pdf",
    )
    s = score_authority(paper, current_year=2026)
    assert s.score > 0.8
    assert s.components["citations"] >= 1.0
    assert s.components["venue"] == 1.0


def test_old_low_citation_blog_scores_low():
    web = WebHit(title="random blog", url="https://medium.test/x", snippet="...")
    s = score_authority(web, current_year=2026)
    assert s.score < 0.4
    assert s.components["venue"] <= 0.3


def test_recency_5y_half_life():
    new = PaperHit(paper_id="n", title="t", year=2026, venue="ACL", citation_count=10)
    old = PaperHit(paper_id="o", title="t", year=2021, venue="ACL", citation_count=10)
    a = score_authority(new, current_year=2026)
    b = score_authority(old, current_year=2026)
    assert pytest.approx(a.components["recency"], rel=0.05) == 1.0
    assert pytest.approx(b.components["recency"], rel=0.05) == 0.5
    assert a.score > b.score


def test_unknown_venue_uses_default():
    paper = PaperHit(paper_id="x", title="t", year=2024, venue=None, citation_count=10)
    s = score_authority(paper, current_year=2026)
    assert s.components["venue"] == 0.3


def test_score_clamped_to_unit_interval():
    paper = PaperHit(paper_id="x", title="t", year=2030, venue="NeurIPS",
                      citation_count=10_000, open_access_pdf="u")
    s = score_authority(paper, current_year=2026)
    assert 0.0 <= s.score <= 1.0
