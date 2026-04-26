"""Tests for combined spec + rubric inference (NL → AgentSpec + Rubric + intermediates)."""
from __future__ import annotations

import pytest

from escalon.intake.spec_inference import (
    InferredOnboardingPayload,
    infer_spec_and_rubric,
    _build_inference_messages,
    _parse_inference_response,
)


def test_build_inference_messages_includes_all_user_signals():
    msgs = _build_inference_messages(
        description="write dark humor jokes",
        values_text="wordplay over puns, brevity",
        good_examples=["why did the chicken... never mind."],
        bad_examples=["roses are red"],
    )
    full = "\n".join(m["content"] for m in msgs)
    assert "write dark humor jokes" in full
    assert "wordplay over puns" in full
    assert "why did the chicken" in full
    assert "roses are red" in full


def test_parse_inference_response_valid():
    raw = '''
    {
      "spec": {
        "block_prompt": "You are a comedian.",
        "model": "openrouter/anthropic/claude-sonnet-4-5",
        "max_tokens": 80,
        "temperature": 0.85,
        "task_description": "Write a one-line dark humor joke."
      },
      "rubric": {
        "criteria": [
          {"name": "wordplay", "description": "...", "weight": 0.4},
          {"name": "darkness", "description": "...", "weight": 0.3},
          {"name": "brevity",  "description": "...", "weight": 0.3}
        ]
      },
      "calibration_seed_intermediates": [
        {"input": "topic: monday", "output": "Mondays again."},
        {"input": "topic: meetings", "output": "I survived the meeting."}
      ]
    }
    '''
    parsed = _parse_inference_response(raw)
    assert isinstance(parsed, InferredOnboardingPayload)
    assert parsed.spec["block_prompt"] == "You are a comedian."
    assert parsed.spec["max_tokens"] == 80
    assert len(parsed.rubric["criteria"]) == 3
    assert sum(c["weight"] for c in parsed.rubric["criteria"]) == pytest.approx(1.0)
    assert len(parsed.calibration_seed_intermediates) == 2


def test_parse_inference_response_strips_code_fences():
    raw = (
        '```json\n'
        '{"spec": {"block_prompt": "x", "model": "m", "max_tokens": 10, "temperature": 0.0, "task_description": "t"}, '
        '"rubric": {"criteria": [{"name": "a", "description": "b", "weight": 1.0}]}, '
        '"calibration_seed_intermediates": []}\n'
        '```'
    )
    parsed = _parse_inference_response(raw)
    assert parsed.spec["block_prompt"] == "x"


def test_parse_inference_response_normalizes_weights():
    raw = (
        '{"spec": {"block_prompt": "p", "model": "m", "max_tokens": 1, "temperature": 0.0, "task_description": "t"}, '
        '"rubric": {"criteria": ['
        '{"name": "a", "description": "x", "weight": 2.0}, '
        '{"name": "b", "description": "x", "weight": 2.0}]}, '
        '"calibration_seed_intermediates": []}'
    )
    parsed = _parse_inference_response(raw)
    weights = [c["weight"] for c in parsed.rubric["criteria"]]
    assert sum(weights) == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_infer_spec_and_rubric_calls_llm():
    """End-to-end: stub the LLM client, verify infer_spec_and_rubric returns an InferredOnboardingPayload."""
    canned = (
        '{"spec": {"block_prompt": "You are a comic.", "model": "openrouter/anthropic/claude-sonnet-4-5", '
        '"max_tokens": 80, "temperature": 0.85, "task_description": "Write a one-line dark humor joke."}, '
        '"rubric": {"criteria": [{"name": "wordplay", "description": "x", "weight": 0.5}, '
        '{"name": "darkness", "description": "x", "weight": 0.5}]}, '
        '"calibration_seed_intermediates": [{"input": "i", "output": "o"}]}'
    )

    class StubClient:
        async def complete(self, model, messages, **kw):
            return canned

    payload = await infer_spec_and_rubric(
        description="dark humor jokes",
        values_text="wordplay",
        good_examples=["a joke i like"],
        bad_examples=["a joke i hate"],
        client=StubClient(),
    )
    assert payload.spec["block_prompt"] == "You are a comic."
    assert len(payload.rubric["criteria"]) == 2
    assert payload.calibration_seed_intermediates[0]["input"] == "i"


@pytest.mark.asyncio
async def test_infer_spec_and_rubric_falls_back_on_invalid_json():
    """When LLM returns garbage, return a templated default + warning, never raise."""
    class BadClient:
        async def complete(self, model, messages, **kw):
            return "this is not json at all"

    payload = await infer_spec_and_rubric(
        description="write haikus",
        values_text=None,
        good_examples=[],
        bad_examples=[],
        client=BadClient(),
    )
    # Falls back to a templated payload, never raises
    assert payload.spec["block_prompt"]
    assert len(payload.rubric["criteria"]) >= 3
    assert payload.warnings, "fallback must surface a warning"


@pytest.mark.asyncio
async def test_infer_spec_and_rubric_empty_description():
    """Empty description short-circuits to fallback."""
    payload = await infer_spec_and_rubric(
        description="",
        values_text=None,
        good_examples=None,
        bad_examples=None,
    )
    assert payload.warnings
