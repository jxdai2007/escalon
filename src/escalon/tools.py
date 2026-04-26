"""D2 discovery tools — Phase 9.

Five async functions backing the discovery LLM's tool-use loop:

  web_search(query, n=5)            -> list[WebHit]   via Brave Search API
  arxiv_search(query, n=5)          -> list[PaperHit] via Semantic Scholar
  paper_metadata(paper_id)          -> PaperMeta      via Semantic Scholar
  github_code_search(query, n=5)    -> list[CodeHit]  via GitHub Code Search
  fetch_url(url)                    -> str|None       direct httpx GET

Each function:
  - degrades to [] / None when its API key env var is absent (offline-friendly);
  - caches GET responses on disk under .escalon_cache/tools/ for ttl_s=3600;
  - retries 5xx up to max_retries=3 with exponential backoff;
  - returns plain pydantic models (so json.dumps works for LLM tool-result return).

Spec §4.10 (tool table + cost realism).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

CACHE_DIR_ENV = "ESCALON_TOOL_CACHE_DIR"
DEFAULT_CACHE_DIR = ".escalon_cache/tools"
DEFAULT_TTL_S = 3600


@dataclass
class _Cache:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _key(self, url: str, headers: dict[str, str]) -> Path:
        material = json.dumps(
            {"url": url, "headers": _redact_headers(headers)},
            sort_keys=True,
        )
        return self.root / (hashlib.sha256(material.encode()).hexdigest() + ".json")

    def get(self, url: str, headers: dict[str, str], ttl_s: int) -> Any | None:
        p = self._key(url, headers)
        if not p.exists():
            return None
        if time.time() - p.stat().st_mtime > ttl_s:
            return None
        try:
            return json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            return None

    def put(self, url: str, headers: dict[str, str], value: Any) -> None:
        p = self._key(url, headers)
        try:
            p.write_text(json.dumps(value))
        except Exception:  # noqa: BLE001
            pass


def _redact_headers(h: dict[str, str]) -> dict[str, str]:
    return {
        k: ("<redacted>" if k.lower() in {"authorization", "x-subscription-token", "x-api-key"} else v)
        for k, v in h.items()
    }


def _default_cache() -> _Cache:
    root = Path(os.environ.get(CACHE_DIR_ENV, DEFAULT_CACHE_DIR))
    return _Cache(root=root)


async def _cached_get(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    cache: _Cache | None = None,
    ttl_s: int = DEFAULT_TTL_S,
    max_retries: int = 3,
    timeout_s: float = 15.0,
) -> Any | None:
    """GET with on-disk cache + 5xx retry. Returns parsed JSON or None on failure."""
    cache = cache or _default_cache()
    headers = headers or {}
    cached = cache.get(url, headers, ttl_s)
    if cached is not None:
        return cached

    backoff = 0.5
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        for _attempt in range(max_retries):
            try:
                resp = await client.get(url, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError):
                await asyncio.sleep(backoff)
                backoff *= 2
                continue
            if 500 <= resp.status_code < 600:
                await asyncio.sleep(backoff)
                backoff *= 2
                continue
            if resp.status_code == 429:
                await asyncio.sleep(min(backoff * 2, 5.0))
                backoff *= 2
                continue
            if resp.status_code >= 400:
                return None
            try:
                value = resp.json()
            except json.JSONDecodeError:
                return None
            cache.put(url, headers, value)
            return value
    return None


# ── Public types (return shapes) ────────────────────────────────────

class WebHit(BaseModel):
    title: str
    url: str
    snippet: str = ""


class PaperHit(BaseModel):
    paper_id: str
    title: str
    abstract: str | None = None
    year: int | None = None
    venue: str | None = None
    citation_count: int = 0
    open_access_pdf: str | None = None


class PaperMeta(PaperHit):
    references_count: int = 0
    has_papers_with_code: bool = False


class CodeHit(BaseModel):
    repo_full_name: str
    path: str
    url: str
    fragment: str = ""


# ── Tool implementations ────────────────────────────────────────────


async def web_search(query: str, *, n: int = 5) -> list[WebHit]:
    """Brave Search. Returns [] when BRAVE_API_KEY is unset."""
    api_key = os.environ.get("BRAVE_API_KEY")
    if not api_key:
        return []
    n = max(1, min(int(n), 20))
    qp = httpx.QueryParams({"q": query})
    url = (
        f"https://api.search.brave.com/res/v1/web/search"
        f"?q={qp['q']}&count={n}"
    )
    headers = {
        "X-Subscription-Token": api_key,
        "Accept": "application/json",
    }
    data = await _cached_get(url, headers=headers)
    if not data:
        return []
    raw = (data.get("web") or {}).get("results") or []
    out: list[WebHit] = []
    for r in raw[:n]:
        try:
            out.append(WebHit(
                title=r.get("title") or "",
                url=r.get("url") or "",
                snippet=r.get("description") or "",
            ))
        except Exception:  # noqa: BLE001
            continue
    return out


async def arxiv_search(query: str, *, n: int = 5) -> list[PaperHit]:
    """Semantic Scholar paper search. Keyless (rate-limited)."""
    n = max(1, min(int(n), 20))
    fields = "title,abstract,year,venue,citationCount,openAccessPdf"
    qp = httpx.QueryParams({"q": query})
    url = (
        f"https://api.semanticscholar.org/graph/v1/paper/search"
        f"?query={qp['q']}&limit={n}&fields={fields}"
    )
    headers: dict[str, str] = {"Accept": "application/json"}
    s2_key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    if s2_key:
        headers["x-api-key"] = s2_key
    data = await _cached_get(url, headers=headers)
    if not data:
        return []
    raw = data.get("data") or []
    out: list[PaperHit] = []
    for r in raw[:n]:
        try:
            pdf = (r.get("openAccessPdf") or {}).get("url")
            out.append(PaperHit(
                paper_id=str(r.get("paperId") or ""),
                title=r.get("title") or "",
                abstract=r.get("abstract"),
                year=r.get("year"),
                venue=r.get("venue"),
                citation_count=int(r.get("citationCount") or 0),
                open_access_pdf=pdf,
            ))
        except Exception:  # noqa: BLE001
            continue
    return out


async def paper_metadata(paper_id: str) -> PaperMeta | None:
    """Semantic Scholar paper detail (citations, references, PDF)."""
    if not paper_id:
        return None
    fields = "title,abstract,year,venue,citationCount,referenceCount,openAccessPdf,externalIds"
    url = f"https://api.semanticscholar.org/graph/v1/paper/{paper_id}?fields={fields}"
    headers: dict[str, str] = {"Accept": "application/json"}
    s2_key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    if s2_key:
        headers["x-api-key"] = s2_key
    data = await _cached_get(url, headers=headers)
    if not data:
        return None
    pdf = (data.get("openAccessPdf") or {}).get("url")
    ext = data.get("externalIds") or {}
    has_pwc = bool(pdf) or any(k in ext for k in ("ArXiv", "DOI", "DBLP"))
    try:
        return PaperMeta(
            paper_id=str(data.get("paperId") or paper_id),
            title=data.get("title") or "",
            abstract=data.get("abstract"),
            year=data.get("year"),
            venue=data.get("venue"),
            citation_count=int(data.get("citationCount") or 0),
            open_access_pdf=pdf,
            references_count=int(data.get("referenceCount") or 0),
            has_papers_with_code=has_pwc,
        )
    except Exception:  # noqa: BLE001
        return None


async def github_code_search(query: str, *, n: int = 5) -> list[CodeHit]:
    """GitHub Code Search. Returns [] when GITHUB_TOKEN is absent."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return []
    n = max(1, min(int(n), 30))
    qp = httpx.QueryParams({"q": query})
    url = (
        f"https://api.github.com/search/code"
        f"?q={qp['q']}&per_page={n}"
    )
    headers = {
        "Accept": "application/vnd.github.text-match+json",
        "Authorization": f"token {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = await _cached_get(url, headers=headers)
    if not data:
        return []
    items = data.get("items") or []
    out: list[CodeHit] = []
    for r in items[:n]:
        try:
            tm = r.get("text_matches") or []
            fragment = tm[0].get("fragment", "") if tm else ""
            out.append(CodeHit(
                repo_full_name=(r.get("repository") or {}).get("full_name") or "",
                path=r.get("path") or "",
                url=r.get("html_url") or "",
                fragment=fragment,
            ))
        except Exception:  # noqa: BLE001
            continue
    return out


async def fetch_url(url: str, *, max_bytes: int = 200_000) -> str | None:
    """Direct GET. Returns text (truncated to max_bytes) or None on error."""
    if not url:
        return None
    cache = _default_cache()
    headers = {"Accept": "text/html, text/plain, application/xml"}
    cache_key_url = f"text::{url}"
    cached = cache.get(cache_key_url, headers, DEFAULT_TTL_S)
    if isinstance(cached, str):
        return cached

    backoff = 0.5
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for _ in range(3):
            try:
                resp = await client.get(url, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError):
                await asyncio.sleep(backoff)
                backoff *= 2
                continue
            if 500 <= resp.status_code < 600:
                await asyncio.sleep(backoff)
                backoff *= 2
                continue
            if resp.status_code >= 400:
                return None
            text = resp.text[:max_bytes] if resp.text else ""
            cache.put(cache_key_url, headers, text)
            return text
    return None
