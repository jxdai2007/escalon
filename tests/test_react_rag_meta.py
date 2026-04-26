"""Tests for react_rag.py — Block.meta flag interpretation (is_critic, is_summarizer).

Cases:
  (a) No inserted blocks → original 1-block behavior preserved.
  (b) Critic block inserted after react_agent → critic runs, step count increases.
  (c) Summarizer block inserted → summarizer step recorded with kind=summarizer.
  (d) Critic flags + behavior=revise_if_flagged → 1 revision turn, final_output updates.
  (e) Critic says "ok" → no revision turn.
  (f) Unknown tool name in react_agent action → graceful handling, no crash.
"""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Any

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.agents.react_rag import build_spec, run_rag
from escalon.eval.client import LLMClient

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TITLES = ["Alpha", "Beta"]
SENTENCES = [["A1 sentence about alpha."], ["B1 sentence about beta."]]

BASE_INPUT: dict[str, Any] = {
    "id": "test-001",
    "question": "Who is Alpha?",
    "answer": "answer-alpha",
    "context_titles": TITLES,
    "context_sentences": SENTENCES,
}

# A valid answer-action JSON response.
_ANSWER_JSON = '{"thought": "I know the answer.", "action": {"name": "answer", "arg": "answer-alpha"}}'
# An intermediate search action.
_SEARCH_JSON = '{"thought": "Let me search.", "action": {"name": "search", "arg": "Alpha"}}'
# An unknown-tool action.
_UNKNOWN_JSON = '{"thought": "Trying bogus.", "action": {"name": "bogus_tool", "arg": "x"}}'
# A revised answer after critic feedback.
_REVISED_ANSWER_JSON = '{"thought": "Revised.", "action": {"name": "answer", "arg": "revised-alpha"}}'
# Critic verdict: flag
_CRITIC_FLAG = '{"verdict": "flag", "suggestion": "Answer seems incomplete."}'
# Critic verdict: ok
_CRITIC_OK = '{"verdict": "ok", "suggestion": "Looks good."}'
# Summarizer output
_SUMMARY_OUT = "Compressed context about Alpha and Beta."


def _patch_complete(monkeypatch, responses: list[str]) -> deque[str]:
    """Monkeypatch LLMClient.complete to pop from a deque of canned responses."""
    q: deque[str] = deque(responses)

    async def fake_complete(self, model, messages, **kwargs):  # noqa: ANN001
        if not q:
            raise AssertionError("Unexpected extra LLM call — response queue exhausted")
        return q.popleft()

    monkeypatch.setattr(LLMClient, "complete", fake_complete)
    return q


def _run(spec: AgentSpec, row: dict[str, Any] | None = None) -> Trace:
    """Run run_rag synchronously."""
    return asyncio.run(run_rag(spec, row or BASE_INPUT))


# ---------------------------------------------------------------------------
# (a) No inserted blocks → original 1-block behavior preserved
# ---------------------------------------------------------------------------

def test_no_inserted_blocks_baseline(monkeypatch) -> None:
    """With just the react_agent block, run_rag should behave as before."""
    spec = build_spec()
    _patch_complete(monkeypatch, [_ANSWER_JSON])

    trace = _run(spec)

    assert trace.final_output == "answer-alpha"
    # Exactly 1 step: the answer turn
    assert len(trace.steps) == 1
    assert trace.steps[0].meta.get("tool") == "answer"
    # passed check
    assert trace.passed is True


# ---------------------------------------------------------------------------
# (b) Critic block inserted after react_agent → critic runs, step count +1
# ---------------------------------------------------------------------------

def test_critic_block_increases_step_count(monkeypatch) -> None:
    """Critic block must run and add at least one step beyond the react loop."""
    spec = build_spec()
    critic = Block(
        id="critic_block",
        name="critic_block",
        prompt="You are a critic.",
        model=spec.blocks[0].model,
        max_tokens=200,
        temperature=0.0,
        meta={
            "is_critic": True,
            "critiques_block_id": "react_agent",
        },
    )
    spec = spec.insert_after("react_agent", critic)

    # react_agent answer + critic call
    _patch_complete(monkeypatch, [_ANSWER_JSON, _CRITIC_OK])

    trace = _run(spec)

    assert trace.final_output == "answer-alpha"
    # Baseline: 1 react step + 1 critic step = 2
    critic_steps = [s for s in trace.steps if s.meta.get("kind") == "critic"]
    assert len(critic_steps) >= 1, "Critic step must appear in trace"
    assert len(trace.steps) >= 2


# ---------------------------------------------------------------------------
# (c) Summarizer block inserted → extra step with kind=summarizer
# ---------------------------------------------------------------------------

def test_summarizer_block_produces_step(monkeypatch) -> None:
    """Summarizer must run (extra step kind=summarizer), react_agent still answers."""
    spec = build_spec()
    summarizer = Block(
        id="ctx_summarizer",
        name="ctx_summarizer",
        prompt="Compress the context.",
        model=spec.blocks[0].model,
        max_tokens=300,
        temperature=0.0,
        meta={"is_summarizer": True},
    )
    spec = spec.insert_before("react_agent", summarizer)

    # summarizer call + react_agent answer
    _patch_complete(monkeypatch, [_SUMMARY_OUT, _ANSWER_JSON])

    trace = _run(spec)

    summarizer_steps = [s for s in trace.steps if s.meta.get("kind") == "summarizer"]
    assert len(summarizer_steps) == 1, "Exactly one summarizer step expected"
    assert summarizer_steps[0].meta["produced_summary"] == len(_SUMMARY_OUT)
    assert trace.final_output == "answer-alpha"


# ---------------------------------------------------------------------------
# (d) Critic flags + behavior=revise_if_flagged → 1 revision turn
# ---------------------------------------------------------------------------

def test_critic_flag_triggers_revision(monkeypatch) -> None:
    """When critic flags and behavior=revise_if_flagged, a revision turn must happen."""
    spec = build_spec()
    critic = Block(
        id="critic_block",
        name="critic_block",
        prompt="You are a strict critic.",
        model=spec.blocks[0].model,
        max_tokens=200,
        temperature=0.0,
        meta={
            "is_critic": True,
            "critiques_block_id": "react_agent",
            "behavior": "revise_if_flagged",
        },
    )
    spec = spec.insert_after("react_agent", critic)

    # react_agent answer → critic flags → react_agent revision → revised answer
    _patch_complete(monkeypatch, [_ANSWER_JSON, _CRITIC_FLAG, _REVISED_ANSWER_JSON])

    trace = _run(spec)

    assert trace.final_output == "revised-alpha"
    revision_steps = [s for s in trace.steps if s.meta.get("kind") == "revision"]
    assert len(revision_steps) == 1, "Exactly one revision step expected"


# ---------------------------------------------------------------------------
# (e) Critic says "ok" → no revision turn
# ---------------------------------------------------------------------------

def test_critic_ok_no_revision(monkeypatch) -> None:
    """When critic returns ok, no revision step should be added."""
    spec = build_spec()
    critic = Block(
        id="critic_block",
        name="critic_block",
        prompt="You are a critic.",
        model=spec.blocks[0].model,
        max_tokens=200,
        temperature=0.0,
        meta={
            "is_critic": True,
            "critiques_block_id": "react_agent",
            "behavior": "revise_if_flagged",
        },
    )
    spec = spec.insert_after("react_agent", critic)

    # react_agent answer + critic ok (no revision call should follow)
    _patch_complete(monkeypatch, [_ANSWER_JSON, _CRITIC_OK])

    trace = _run(spec)

    assert trace.final_output == "answer-alpha"
    revision_steps = [s for s in trace.steps if s.meta.get("kind") == "revision"]
    assert len(revision_steps) == 0, "No revision step when critic says ok"


# ---------------------------------------------------------------------------
# (f) Unknown tool name → handled gracefully, no crash
# ---------------------------------------------------------------------------

def test_unknown_tool_no_crash(monkeypatch) -> None:
    """If react_agent emits an unknown tool action, it should be handled gracefully."""
    spec = build_spec()

    # First turn: unknown tool → second turn: answer
    _patch_complete(monkeypatch, [_UNKNOWN_JSON, _ANSWER_JSON])

    trace = _run(spec)

    # Should complete without raising
    assert trace.final_output == "answer-alpha"
    # The unknown-tool step must appear
    unknown_steps = [s for s in trace.steps if s.meta.get("tool") == "bogus_tool"]
    assert len(unknown_steps) == 1


# ---------------------------------------------------------------------------
# Bonus: summarizer + critic together (integration)
# ---------------------------------------------------------------------------

def test_summarizer_and_critic_together(monkeypatch) -> None:
    """Both summarizer and critic operate in the same spec without interference."""
    spec = build_spec()
    summarizer = Block(
        id="ctx_summarizer",
        name="ctx_summarizer",
        prompt="Compress the context.",
        model=spec.blocks[0].model,
        max_tokens=300,
        temperature=0.0,
        meta={"is_summarizer": True},
    )
    critic = Block(
        id="critic_block",
        name="critic_block",
        prompt="You are a critic.",
        model=spec.blocks[0].model,
        max_tokens=200,
        temperature=0.0,
        meta={
            "is_critic": True,
            "critiques_block_id": "react_agent",
        },
    )
    spec = spec.insert_before("react_agent", summarizer)
    spec = spec.insert_after("react_agent", critic)

    # summarizer + react_agent answer + critic ok
    _patch_complete(monkeypatch, [_SUMMARY_OUT, _ANSWER_JSON, _CRITIC_OK])

    trace = _run(spec)

    kinds = [s.meta.get("kind") for s in trace.steps]
    assert "summarizer" in kinds
    assert "critic" in kinds
    assert trace.final_output == "answer-alpha"
