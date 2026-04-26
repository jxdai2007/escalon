"""Agentic-selector tool layer: OpenAI tool definitions + dispatcher.

Tools split into:
  - search (key-gated, soft fallback per spec Q9)
  - reflection (always-on, see Task 10)
  - output (always-on, see Task 11)

Each dispatched tool emits events via context["emit"] so the frontend rail
renders live updates.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Callable

from .. import tools as _tools_module


@dataclass
class RegisteredTool:
    """One tool available to the agentic selector."""
    name: str
    definition: dict           # OpenAI tools-spec entry
    handler: Callable[..., Any]  # async (arguments, context) -> dict


@dataclass
class ToolRegistry:
    """Collection of tools; gated by environment at construction time."""
    tools: list[RegisteredTool]

    def tool_definitions_by_name(self) -> dict[str, dict]:
        return {t.name: t.definition for t in self.tools}

    def tool_definitions_list(self) -> list[dict]:
        return [t.definition for t in self.tools]

    def get(self, name: str) -> RegisteredTool | None:
        for t in self.tools:
            if t.name == name:
                return t
        return None


# ─────────────────────────────────────────────────────────────────────────
# Search-tool definitions
# ─────────────────────────────────────────────────────────────────────────

def _search_def(name: str, description: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "search query, 4-8 words"},
                    "n": {"type": "integer", "description": "max results", "default": 3},
                },
                "required": ["query"],
            },
        },
    }


def _hit_to_finding(h: Any, query: str) -> dict:
    """Normalize various hit types (PaperHit, WebHit, CodeHit) into the discovery_finding payload shape."""
    return {
        "title": getattr(h, "title", "(untitled)"),
        "source_url": getattr(h, "source_url", getattr(h, "url", "")),
        "excerpt": getattr(h, "excerpt", "") or "",
        "authority_score": getattr(h, "authority_score", 0.0),
        "authority_components": getattr(h, "authority_components", {}) or {},
        "query": query,
    }


async def _handle_search(
    fn,
    arguments: dict,
    context: dict,
    *,
    tool_name: str,
) -> dict:
    """Generic search-tool handler — calls underlying search fn and emits events."""
    query = arguments.get("query", "")
    n = arguments.get("n", 3)
    emit = context.get("emit")
    if emit:
        emit("discovery_started", {"query": query, "trigger": "agentic", "tool": tool_name})

    try:
        hits = await fn(query, n=n)
    except Exception as e:
        if emit:
            emit("discovery_completed", {"query": query, "n_findings": 0,
                                         "error": f"{type(e).__name__}: {e}"})
        return {"error": f"{type(e).__name__}: {e}", "findings": []}

    findings = [_hit_to_finding(h, query) for h in hits]
    if emit:
        for f in findings:
            emit("discovery_finding", f)
        emit("discovery_completed", {"query": query, "n_findings": len(findings)})

    return {"findings": findings}


def _arxiv_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.arxiv_search, arguments, context, tool_name="arxiv_search")


def _web_search_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.web_search, arguments, context, tool_name="web_search")


def _github_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.github_code_search, arguments, context, tool_name="github_code_search")


async def _fetch_url_handler(arguments: dict, context: dict) -> dict:
    url = arguments.get("url", "")
    max_chars = arguments.get("max_chars", 20000)
    try:
        content = await _tools_module.fetch_url(url, max_bytes=max_chars)
        return {"content": content, "url": url}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}", "url": url}


def _fetch_url_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch a web page or paper URL and return up to max_chars of text. Use after arxiv_search/web_search to read content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 20000},
                },
                "required": ["url"],
            },
        },
    }


# ─────────────────────────────────────────────────────────────────────────
# Registry construction
# ─────────────────────────────────────────────────────────────────────────

def build_tool_registry(*, env: dict[str, str] | None = None) -> ToolRegistry:
    """Build a ToolRegistry honoring env-key gating per spec Q9.

    Args:
        env: dict to check for keys (default os.environ).
    """
    env = env if env is not None else dict(os.environ)
    tools: list[RegisteredTool] = []

    # arxiv — always available (anonymous works)
    tools.append(RegisteredTool(
        name="arxiv_search",
        definition=_search_def(
            "arxiv_search",
            "Search arXiv for academic papers matching a query. Returns up to n results with authority scores.",
        ),
        handler=_arxiv_handler,
    ))

    # fetch_url — always available
    tools.append(RegisteredTool(
        name="fetch_url",
        definition=_fetch_url_def(),
        handler=_fetch_url_handler,
    ))

    # web_search — gated by BRAVE_API_KEY
    if env.get("BRAVE_API_KEY"):
        tools.append(RegisteredTool(
            name="web_search",
            definition=_search_def(
                "web_search",
                "Search the web (Brave) for blog posts, tutorials, or non-academic resources.",
            ),
            handler=_web_search_handler,
        ))

    # github_code_search — gated by GITHUB_TOKEN (anon also works at low rate; keep gated for now)
    if env.get("GITHUB_TOKEN"):
        tools.append(RegisteredTool(
            name="github_code_search",
            definition=_search_def(
                "github_code_search",
                "Search GitHub code for working implementations of a technique.",
            ),
            handler=_github_handler,
        ))

    return ToolRegistry(tools=tools)


# ─────────────────────────────────────────────────────────────────────────
# Dispatcher
# ─────────────────────────────────────────────────────────────────────────

async def dispatch_tool(
    *,
    registry: ToolRegistry,
    name: str,
    arguments: dict,
    context: dict,
) -> dict:
    """Look up a tool by name and call its handler.

    Returns either a success dict or `{"error": "..."}` for the agent to recover from.
    Tools that aren't registered (key missing) return a clear `error` payload
    explaining which key is missing.
    """
    t = registry.get(name)
    if t is None:
        return {"error": _missing_tool_error(name)}
    res = t.handler(arguments, context)
    if asyncio.iscoroutine(res):
        res = await res
    return res


def _missing_tool_error(name: str) -> str:
    return {
        "web_search": "tool 'web_search' not available — set BRAVE_API_KEY to enable Brave web search",
        "github_code_search": "tool 'github_code_search' not available — set GITHUB_TOKEN to enable",
    }.get(name, f"tool {name!r} not registered")
