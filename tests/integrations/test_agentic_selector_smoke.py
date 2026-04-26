"""End-to-end smoke for the agentic selector with a real LLM.

Skipped by default. Enable with:
    pytest tests/integrations/test_agentic_selector_smoke.py -v -m smoke
"""
from __future__ import annotations

import os
import sqlite3

import pytest

from escalon.introspect.agentic_selector import agentic_select_strategies
from escalon.loop.storage import init_schema

pytestmark = pytest.mark.smoke


@pytest.mark.asyncio
async def test_real_llm_humor_animals(tmp_path):
    if not os.environ.get("OPENROUTER_API_KEY"):
        pytest.skip("OPENROUTER_API_KEY not set")

    db = tmp_path / "smoke.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    emitted: list[tuple[str, dict]] = []
    result = await agentic_select_strategies(
        loop_id="smoke-1",
        iter_n=1,
        conn=conn,
        valid_block_ids={"block_0"},
        diagnosis_summary=(
            "root_cause: animal humor agent produces tired puns; "
            "council split on humor (4.2) vs originality (1.8); "
            "top_blame: ['block_0']"
        ),
        emit=lambda kind, data: emitted.append((kind, data)),
        env=dict(os.environ),
        step_budget=10,
    )

    assert len(result.picks) >= 1
    print(f"steps_used={result.steps_used}, tools={result.tools_called}")
    print(f"picks_breakdown={result.picks_kind_breakdown}")
    print(f"first pick: {result.picks[0]}")

    search_tools = {"arxiv_search", "web_search", "github_code_search", "fetch_url"}
    assert any(t in result.tools_called for t in search_tools), (
        f"expected at least one search call, got: {result.tools_called}"
    )

    kinds = {k for k, _ in emitted}
    assert "selector_thought" in kinds or "discovery_started" in kinds, (
        f"expected discovery or thought events, got: {kinds}"
    )

    conn.close()
