"""Agentic selector loop driver — happy path (Task 12) + coercion path (Task 13)."""
from __future__ import annotations

import sqlite3
from unittest.mock import AsyncMock, patch

import pytest

from escalon.eval.client import LLMClient, ToolCall, ToolCallResult
from escalon.introspect.agentic_selector import agentic_select_strategies
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


@pytest.mark.asyncio
async def test_agentic_selector_terminates_on_final_picks(conn, monkeypatch):
    """Mocked LLM emits final_picks immediately — selector returns picks unchanged."""

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        return ToolCallResult(
            content=None,
            tool_calls=[
                ToolCall(
                    id="c1", name="final_picks",
                    arguments={
                        "picks": [
                            {"kind": "atomic", "strategy": "self-consistency",
                             "target": "block_0", "rationale": "test"},
                        ],
                        "research_trace": {"queries_run": [], "papers_read": [],
                                            "library_proposals_consulted": [],
                                            "synthesis_reasoning": ""},
                    },
                ),
            ],
            tokens_in=10, tokens_out=20, reasoning_tokens=5,
        )

    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat):
        result = await agentic_select_strategies(
            loop_id="loop1",
            iter_n=1,
            conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="root cause: weak prompt",
            emit=lambda kind, data: emitted.append((kind, data)),
            env={},
        )

    assert result.picks_kind_breakdown == {"atomic": 1, "composed": 0}
    assert len(result.picks) == 1
    assert result.picks[0]["strategy"] == "self-consistency"
    assert result.steps_used == 1


@pytest.mark.asyncio
async def test_agentic_selector_runs_search_then_final(conn):
    """LLM does an arxiv search, then emits final_picks. Steps = 2."""

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        # First call → arxiv_search; second → final_picks
        # Decide based on number of messages so far
        n_assistant = sum(1 for m in messages if m.get("role") == "assistant")
        if n_assistant == 0:
            return ToolCallResult(
                content=None,
                tool_calls=[ToolCall(
                    id="c1", name="arxiv_search",
                    arguments={"query": "self-refine humor", "n": 3},
                )],
                tokens_in=10, tokens_out=20, reasoning_tokens=0,
            )
        return ToolCallResult(
            content=None,
            tool_calls=[ToolCall(
                id="c2", name="final_picks",
                arguments={
                    "picks": [{"kind": "atomic", "strategy": "self-refine",
                               "target": "block_0", "rationale": "from paper"}],
                    "research_trace": {"queries_run": ["self-refine humor"],
                                        "papers_read": [],
                                        "library_proposals_consulted": [],
                                        "synthesis_reasoning": ""},
                },
            )],
            tokens_in=10, tokens_out=20, reasoning_tokens=0,
        )

    fake_arxiv_hit = type("PH", (), {
        "title": "Self-Refine", "source_url": "https://arxiv.org/abs/2303.17651",
        "excerpt": "...", "authority_score": 0.8, "authority_components": {},
    })()
    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat), \
         patch("escalon.tools.arxiv_search", AsyncMock(return_value=[fake_arxiv_hit])):
        result = await agentic_select_strategies(
            loop_id="loop1",
            iter_n=1,
            conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="root: weak prompt",
            emit=lambda kind, data: emitted.append((kind, data)),
            env={},
        )

    assert result.steps_used == 2
    assert result.picks[0]["strategy"] == "self-refine"
    # Discovery events emitted
    assert any(k == "discovery_started" for k, _ in emitted)
    assert any(k == "discovery_finding" for k, _ in emitted)


@pytest.mark.asyncio
async def test_agentic_selector_coerces_at_step_budget(conn):
    """LLM never emits final_picks; selector hits budget, coerces final pick."""
    call_count = {"n": 0}

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        call_count["n"] += 1
        # During budget loop: keep calling arxiv_search forever
        # On coercion call (last one), emit final_picks
        if call_count["n"] <= 3:
            return ToolCallResult(
                content=None,
                tool_calls=[ToolCall(
                    id=f"c{call_count['n']}", name="arxiv_search",
                    arguments={"query": "stuck", "n": 3},
                )],
                tokens_in=10, tokens_out=20, reasoning_tokens=0,
            )
        # Coercion call — model finally emits final_picks
        return ToolCallResult(
            content=None,
            tool_calls=[ToolCall(
                id="cfinal", name="final_picks",
                arguments={
                    "picks": [{"kind": "atomic", "strategy": "self-consistency",
                               "target": "block_0", "rationale": "coerced"}],
                    "research_trace": {"queries_run": ["stuck"], "papers_read": [],
                                        "library_proposals_consulted": [],
                                        "synthesis_reasoning": "ran out of steps"},
                },
            )],
            tokens_in=10, tokens_out=20, reasoning_tokens=0,
        )

    fake_hit = type("PH", (), {
        "title": "X", "source_url": "https://x", "excerpt": "",
        "authority_score": 0.5, "authority_components": {},
    })()
    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat), \
         patch("escalon.tools.arxiv_search", AsyncMock(return_value=[fake_hit])):
        result = await agentic_select_strategies(
            loop_id="loop1", iter_n=1, conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="x",
            emit=lambda k, d: emitted.append((k, d)),
            env={},
            step_budget=3,  # tight budget to force coercion
        )

    assert result.coerced is True
    assert any(k == "step_budget_exceeded" for k, _ in emitted)
    assert len(result.picks) == 1
    assert result.picks[0]["rationale"] == "coerced"
