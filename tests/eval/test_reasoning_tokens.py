"""Task 2 — _extract_reasoning_tokens helper."""

from types import SimpleNamespace

import pytest

from escalon.eval.client import _extract_reasoning_tokens


def test_returns_zero_when_usage_is_none():
    assert _extract_reasoning_tokens(None) == 0


def test_returns_zero_when_no_reasoning_field():
    usage = SimpleNamespace()
    assert _extract_reasoning_tokens(usage) == 0


def test_openai_o1_completion_tokens_details():
    details = SimpleNamespace(reasoning_tokens=77)
    usage = SimpleNamespace(completion_tokens_details=details)
    assert _extract_reasoning_tokens(usage) == 77


def test_gemini_thoughts_token_count():
    usage = SimpleNamespace(thoughts_token_count=42)
    assert _extract_reasoning_tokens(usage) == 42


def test_completion_tokens_details_none_returns_zero():
    usage = SimpleNamespace(completion_tokens_details=None)
    assert _extract_reasoning_tokens(usage) == 0
