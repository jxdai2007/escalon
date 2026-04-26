"""Tests for escalon.eval.judge_panel._parse_verdict."""

from __future__ import annotations

import pytest

from escalon.eval.judge_panel import _parse_verdict


@pytest.mark.parametrize(
    "raw,expected",
    [
        # valid JSON
        ('{"verdict":"A","reason":"x"}', "A"),
        ('{"verdict":"B","reason":"x"}', "B"),
        ('{"verdict":"tie","reason":"x"}', "tie"),
        # upper/lower
        ('{"verdict":"a","reason":""}', "A"),
        ('{"verdict":"TIE","reason":""}', "tie"),
        # whitespace around JSON
        ('  \n{"verdict": "A", "reason": "x"}  ', "A"),
        # truncated JSON — the observed Gemini failure mode
        ('{"verdict": "', "tie"),           # truncated before value
        ('{"verdict": "A"', "A"),            # kv-regex rescues
        ('{"verdict": "B", "reason": "tru', "B"),
        # prose fallback
        ("After thought, the verdict is A because…", "A"),
        ("Winner is B.", "B"),
        ('Answer: tie — they are equal', "tie"),
        # must NOT false-match: prose that only mentions "Output A"/"A [content]" without verdict word
        ("A golden retriever is the funnier premise than a generic statement.", "tie"),
        ("The phrase beginning with A is clearly better.", "tie"),
        # garbage
        ("", "tie"),
        ("totally unrelated response", "tie"),
        ("   ", "tie"),
    ],
)
def test_parse_verdict(raw: str, expected: str) -> None:
    got, _reason = _parse_verdict(raw)
    assert got == expected, f"raw={raw!r}"


def test_parse_verdict_returns_reason_string() -> None:
    _, reason = _parse_verdict('{"verdict":"A","reason":"funny wordplay"}')
    assert "funny wordplay" in reason


def test_parse_verdict_truncated_reason_fallback() -> None:
    _, reason = _parse_verdict('{"verdict": "A"')
    # Should include a recovery marker + some raw text
    assert "recovered" in reason or len(reason) > 0


def test_parse_verdict_non_string_verdict_fallback() -> None:
    # Judge returned a number where string expected — fall through
    got, _ = _parse_verdict('{"verdict": 1, "reason": "x"}')
    assert got == "tie"
