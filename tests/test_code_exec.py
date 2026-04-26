"""Tests for escalon.eval.code_exec — solution assembly + subprocess runner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from escalon.eval.code_exec import _assemble_solution, run_humaneval

ROOT = Path(__file__).resolve().parents[1]
HE_PATH = ROOT / "data" / "humaneval.jsonl"


# --- solution assembly heuristic ---


def test_assemble_solution_body_only() -> None:
    prompt = "def f(x):\n    '''double'''\n"
    body = "    return x * 2\n"
    out = _assemble_solution(prompt, body, "f")
    # Prompt concatenated with body
    assert "def f(x):" in out
    assert "return x * 2" in out


def test_assemble_solution_full_function() -> None:
    prompt = "def f(x):\n    '''double'''\n"
    full = "def f(x):\n    return x * 2\n"
    out = _assemble_solution(prompt, full, "f")
    # Candidate had the signature → used as-is, no double-signature
    assert out.count("def f(") == 1


def test_assemble_solution_full_function_with_extras() -> None:
    prompt = "def f(x):\n    '''double'''\n"
    full = "import math\n\ndef f(x):\n    return math.floor(x * 2)\n"
    out = _assemble_solution(prompt, full, "f")
    assert out.count("def f(") == 1
    assert "import math" in out


# --- subprocess runner ---


def _load_humaneval_rows() -> list[dict]:
    rows = []
    with HE_PATH.open() as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


@pytest.mark.skipif(not HE_PATH.exists(), reason="humaneval.jsonl not downloaded")
def test_run_humaneval_canonical_passes() -> None:
    rows = _load_humaneval_rows()
    for row in rows[:3]:
        res = run_humaneval(row["prompt"], row["canonical_solution"], row["test"], row["entry_point"])
        assert res.passed, f"{row['task_id']}: {res.error[:200]}"
        assert not res.timed_out


@pytest.mark.skipif(not HE_PATH.exists(), reason="humaneval.jsonl not downloaded")
def test_run_humaneval_broken_solution_fails() -> None:
    row = _load_humaneval_rows()[0]
    res = run_humaneval(row["prompt"], "    return []\n", row["test"], row["entry_point"])
    assert not res.passed
    assert res.error  # non-empty


def test_run_humaneval_timeout() -> None:
    prompt = "def f(n):\n    '''loop forever'''\n"
    body = "    while True:\n        pass\n"
    test_suite = "def check(candidate):\n    candidate(1)\n"
    res = run_humaneval(prompt, body, test_suite, "f", timeout_s=1.0)
    assert res.timed_out
    assert not res.passed


def test_run_humaneval_syntax_error() -> None:
    prompt = "def f(x):\n"
    body = "    this is not python\n"
    test_suite = "def check(candidate):\n    assert candidate(1) == 1\n"
    res = run_humaneval(prompt, body, test_suite, "f")
    assert not res.passed
    assert "SyntaxError" in res.error or "invalid syntax" in res.error or res.error
