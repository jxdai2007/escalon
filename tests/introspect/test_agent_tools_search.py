"""Search-tool registration + dispatch (Task 9)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from escalon.introspect.agent_tools import build_tool_registry, dispatch_tool


@pytest.mark.asyncio
async def test_arxiv_always_registered():
    reg = build_tool_registry(env={})  # no keys
    assert "arxiv_search" in reg.tool_definitions_by_name()


@pytest.mark.asyncio
async def test_web_search_gated_by_brave_key():
    reg_no_key = build_tool_registry(env={})
    assert "web_search" not in reg_no_key.tool_definitions_by_name()

    reg_with_key = build_tool_registry(env={"BRAVE_API_KEY": "fake"})
    assert "web_search" in reg_with_key.tool_definitions_by_name()


@pytest.mark.asyncio
async def test_dispatch_arxiv_search():
    fake_hits = [
        type("PH", (), {
            "title": "Self-Refine", "source_url": "https://arxiv.org/abs/2303.17651",
            "excerpt": "...", "authority_score": 0.85,
            "authority_components": {"venue_tier": "neurips", "citations": 200,
                                     "recency_years": 2, "has_code": True},
        })()
    ]
    with patch("escalon.tools.arxiv_search", AsyncMock(return_value=fake_hits)):
        reg = build_tool_registry(env={})
        result = await dispatch_tool(
            registry=reg,
            name="arxiv_search",
            arguments={"query": "self-refine humor", "n": 5},
            context={"loop_id": "test", "iter_n": 1, "step": 1, "emit": lambda *a, **k: None},
        )
    assert "findings" in result
    assert len(result["findings"]) == 1
    assert result["findings"][0]["title"] == "Self-Refine"


@pytest.mark.asyncio
async def test_dispatch_unregistered_tool_returns_error():
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="web_search",
        arguments={"query": "x"},
        context={"loop_id": "t", "iter_n": 1, "step": 1, "emit": lambda *a, **k: None},
    )
    assert "error" in result
    assert "BRAVE_API_KEY" in result["error"]
