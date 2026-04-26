"""Tests for gentle rubric evolution: rewrite drifted criterion descriptions."""
from __future__ import annotations

import pytest

from escalon.api.models import Rubric, RubricCriterion
from escalon.eval.rubric_evolution import (
    evolve_rubric_gentle,
    _build_evolution_messages,
    _parse_evolved_rubric,
)


def _rubric():
    return Rubric(criteria=[
        RubricCriterion(name="clarity", description="is the output clear", weight=0.4),
        RubricCriterion(name="brevity", description="is it concise", weight=0.3),
        RubricCriterion(name="accuracy", description="is it correct", weight=0.3),
    ])


def test_build_evolution_messages_includes_drift_evidence():
    """Prompt must surface the drifted criterion + council rationales."""
    rubric = _rubric()
    drifted = ["clarity"]
    rationales = {
        "clarity": [
            "the output uses jargon a novice wouldn't understand",
            "the formatting is dense — needs whitespace",
        ],
    }
    msgs = _build_evolution_messages(prev_rubric=rubric, drifted=drifted, rationales=rationales)
    full = "\n".join(m["content"] for m in msgs)
    assert "clarity" in full
    assert "jargon" in full
    assert "whitespace" in full
    # The non-drifted criteria are listed too (so the LLM keeps them stable)
    assert "brevity" in full and "accuracy" in full


def test_parse_evolved_rubric_valid():
    raw = '''
    {
      "criteria": [
        {"name": "clarity", "description": "explicitly avoids jargon and uses progressive disclosure", "weight": 0.4},
        {"name": "brevity", "description": "is it concise", "weight": 0.3},
        {"name": "accuracy", "description": "is it correct", "weight": 0.3}
      ]
    }
    '''
    parsed = _parse_evolved_rubric(raw)
    assert parsed is not None
    assert len(parsed.criteria) == 3
    clarity = next(c for c in parsed.criteria if c.name == "clarity")
    assert "progressive disclosure" in clarity.description
    # Weights sum to ~1.0
    assert abs(sum(c.weight for c in parsed.criteria) - 1.0) < 0.01


def test_parse_evolved_rubric_strips_code_fences():
    raw = '```json\n{"criteria": [{"name": "x", "description": "y", "weight": 1.0}]}\n```'
    parsed = _parse_evolved_rubric(raw)
    assert parsed is not None
    assert parsed.criteria[0].name == "x"


def test_parse_evolved_rubric_normalizes_weights():
    raw = '{"criteria": [{"name": "a", "description": "x", "weight": 2.0}, {"name": "b", "description": "y", "weight": 2.0}]}'
    parsed = _parse_evolved_rubric(raw)
    assert sum(c.weight for c in parsed.criteria) == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_evolve_rubric_gentle_calls_llm_returns_new_rubric():
    """End-to-end: stub LLM, verify a new rubric returns with the drifted criterion edited."""
    rubric = _rubric()
    canned = (
        '{"criteria": ['
        '{"name": "clarity", "description": "avoids jargon, uses progressive disclosure", "weight": 0.4}, '
        '{"name": "brevity", "description": "is it concise", "weight": 0.3}, '
        '{"name": "accuracy", "description": "is it correct", "weight": 0.3}]}'
    )

    class StubClient:
        async def complete(self, model, messages, **kw):
            return canned

    new_rubric = await evolve_rubric_gentle(
        prev_rubric=rubric,
        drifted=["clarity"],
        rationales={"clarity": ["uses jargon"]},
        client=StubClient(),
    )
    assert new_rubric is not None
    clarity = next(c for c in new_rubric.criteria if c.name == "clarity")
    assert "progressive disclosure" in clarity.description


@pytest.mark.asyncio
async def test_evolve_rubric_gentle_falls_back_to_prev_on_invalid_json():
    """If the LLM returns garbage, return the previous rubric unchanged. Never raise."""
    rubric = _rubric()

    class BadClient:
        async def complete(self, model, messages, **kw):
            return "not json"

    new_rubric = await evolve_rubric_gentle(
        prev_rubric=rubric,
        drifted=["clarity"],
        rationales={"clarity": ["x"]},
        client=BadClient(),
    )
    # Falls back to prev — same descriptions
    clarity = next(c for c in new_rubric.criteria if c.name == "clarity")
    assert clarity.description == "is the output clear"


@pytest.mark.asyncio
async def test_evolve_rubric_gentle_no_drift_returns_prev():
    """Empty drifted list — no LLM call, return prev rubric verbatim."""
    rubric = _rubric()
    new_rubric = await evolve_rubric_gentle(
        prev_rubric=rubric,
        drifted=[],
        rationales={},
    )
    assert new_rubric is rubric  # exact identity, no copy needed
