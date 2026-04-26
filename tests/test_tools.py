"""Phase 9 D2 tools — tests for cache/retry helper + 5 tools.

Spec §4.10 tool table.
"""
from __future__ import annotations

import httpx
import pytest
import respx

from escalon.tools import _Cache, _cached_get


# ── Cache + retry helper ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_cached_get_caches_first_call(tmp_path):
    cache = _Cache(root=tmp_path)
    with respx.mock(base_url="https://example.test") as mock:
        route = mock.get("/x").mock(return_value=httpx.Response(200, json={"hi": 1}))
        r1 = await _cached_get("https://example.test/x", headers={}, cache=cache, ttl_s=60)
        r2 = await _cached_get("https://example.test/x", headers={}, cache=cache, ttl_s=60)
        assert r1 == {"hi": 1}
        assert r2 == {"hi": 1}
        assert route.call_count == 1


@pytest.mark.asyncio
async def test_cached_get_retries_on_5xx(tmp_path):
    cache = _Cache(root=tmp_path)
    with respx.mock(base_url="https://example.test") as mock:
        route = mock.get("/y").mock(side_effect=[
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, json={"ok": True}),
        ])
        out = await _cached_get(
            "https://example.test/y", headers={}, cache=cache, ttl_s=60, max_retries=3,
        )
        assert out == {"ok": True}
        assert route.call_count == 3


@pytest.mark.asyncio
async def test_cached_get_returns_none_after_max_retries(tmp_path):
    cache = _Cache(root=tmp_path)
    with respx.mock(base_url="https://example.test") as mock:
        mock.get("/z").mock(return_value=httpx.Response(500))
        out = await _cached_get(
            "https://example.test/z", headers={}, cache=cache, ttl_s=60, max_retries=2,
        )
        assert out is None


# ── web_search ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_web_search_returns_hits(monkeypatch, tmp_path):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import web_search

    payload = {
        "web": {"results": [
            {"title": "Anchoring bias in LLM evaluation",
             "url": "https://example.test/a",
             "description": "Anchors bias judges..."},
            {"title": "Calibration anchors for creative writing",
             "url": "https://example.test/b",
             "description": "..."},
        ]},
    }
    with respx.mock() as mock:
        route = mock.get("https://api.search.brave.com/res/v1/web/search").mock(
            return_value=httpx.Response(200, json=payload),
        )
        hits = await web_search("anchoring bias mitigation creative LLM", n=5)
        assert len(hits) == 2
        assert hits[0].title == "Anchoring bias in LLM evaluation"
        assert hits[0].url == "https://example.test/a"
        assert "Anchors bias" in hits[0].snippet
        sent_headers = route.calls[0].request.headers
        assert sent_headers.get("x-subscription-token") == "test-key"


@pytest.mark.asyncio
async def test_web_search_empty_when_key_missing(monkeypatch, tmp_path):
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import web_search

    hits = await web_search("anything")
    assert hits == []


@pytest.mark.asyncio
async def test_web_search_returns_empty_on_500(monkeypatch, tmp_path):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import web_search

    with respx.mock() as mock:
        mock.get("https://api.search.brave.com/res/v1/web/search").mock(
            return_value=httpx.Response(500),
        )
        hits = await web_search("anything", n=5)
        assert hits == []


# ── arxiv_search ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_arxiv_search_returns_papers(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import arxiv_search

    payload = {"data": [
        {
            "paperId": "abc123",
            "title": "Calibrating creative LLM judges",
            "abstract": "we show that...",
            "year": 2024,
            "venue": "ACL",
            "citationCount": 42,
            "openAccessPdf": {"url": "https://example.test/abc.pdf"},
        },
        {
            "paperId": "def456",
            "title": "Anchor-based scoring",
            "abstract": None,
            "year": 2023,
            "venue": None,
            "citationCount": 5,
            "openAccessPdf": None,
        },
    ]}
    with respx.mock() as mock:
        mock.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
            return_value=httpx.Response(200, json=payload),
        )
        out = await arxiv_search("anchoring creative writing")
        assert len(out) == 2
        assert out[0].paper_id == "abc123"
        assert out[0].citation_count == 42
        assert out[0].venue == "ACL"
        assert out[0].open_access_pdf == "https://example.test/abc.pdf"
        assert out[1].open_access_pdf is None


@pytest.mark.asyncio
async def test_arxiv_search_returns_empty_on_500(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import arxiv_search

    with respx.mock() as mock:
        mock.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
            return_value=httpx.Response(500),
        )
        assert await arxiv_search("x") == []


# ── paper_metadata ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_paper_metadata_returns_meta(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import paper_metadata

    with respx.mock() as mock:
        mock.get("https://api.semanticscholar.org/graph/v1/paper/abc123").mock(
            return_value=httpx.Response(200, json={
                "paperId": "abc123",
                "title": "X",
                "abstract": "...",
                "year": 2024,
                "venue": "NeurIPS",
                "citationCount": 100,
                "referenceCount": 80,
                "openAccessPdf": {"url": "u"},
                "externalIds": {"ArXiv": "2406.10522"},
            }),
        )
        meta = await paper_metadata("abc123")
        assert meta is not None
        assert meta.paper_id == "abc123"
        assert meta.references_count == 80
        assert meta.has_papers_with_code is True


@pytest.mark.asyncio
async def test_paper_metadata_404_returns_none(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import paper_metadata

    with respx.mock() as mock:
        mock.get("https://api.semanticscholar.org/graph/v1/paper/missing").mock(
            return_value=httpx.Response(404),
        )
        assert await paper_metadata("missing") is None


# ── github_code_search ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_github_code_search_returns_hits(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_xxx")
    from escalon.tools import github_code_search

    payload = {"items": [
        {
            "repository": {"full_name": "owner/repo1"},
            "path": "src/anchors.py",
            "html_url": "https://github.com/owner/repo1/blob/main/src/anchors.py",
            "text_matches": [{"fragment": "def calibrate_anchors(...): ..."}],
        },
        {
            "repository": {"full_name": "owner/repo2"},
            "path": "tests/test_anchor.py",
            "html_url": "https://github.com/owner/repo2/blob/main/tests/test_anchor.py",
            "text_matches": [],
        },
    ]}
    with respx.mock() as mock:
        route = mock.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(200, json=payload),
        )
        out = await github_code_search("calibrate anchors")
        assert len(out) == 2
        assert out[0].repo_full_name == "owner/repo1"
        assert "calibrate_anchors" in out[0].fragment
        assert route.calls[0].request.headers.get("authorization", "").startswith("token ")


@pytest.mark.asyncio
async def test_github_code_search_empty_when_no_token(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    from escalon.tools import github_code_search

    out = await github_code_search("anything")
    assert out == []


# ── fetch_url ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_fetch_url_returns_text(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import fetch_url

    with respx.mock() as mock:
        mock.get("https://example.test/page").mock(
            return_value=httpx.Response(200, text="<html>hello</html>"),
        )
        out = await fetch_url("https://example.test/page")
        assert out == "<html>hello</html>"


@pytest.mark.asyncio
async def test_fetch_url_truncates_large_body(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import fetch_url

    big = "x" * 500_000
    with respx.mock() as mock:
        mock.get("https://example.test/big").mock(
            return_value=httpx.Response(200, text=big),
        )
        out = await fetch_url("https://example.test/big")
        assert out is not None
        assert len(out) <= 200_000


@pytest.mark.asyncio
async def test_fetch_url_returns_none_on_error(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALON_TOOL_CACHE_DIR", str(tmp_path))
    from escalon.tools import fetch_url

    with respx.mock() as mock:
        mock.get("https://example.test/err").mock(
            return_value=httpx.Response(500),
        )
        out = await fetch_url("https://example.test/err")
        assert out is None
