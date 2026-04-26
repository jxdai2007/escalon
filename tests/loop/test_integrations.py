"""Tests for real-eval adapters. Uses existing escalon.eval primitives.

These are integration smoke tests — they verify the adapters wire correctly to the
existing code. Actual end-to-end LLM calls are not exercised here.
"""

from __future__ import annotations

from escalon.loop.integrations import (
    make_diagnose_fn,
    make_eval_fn,
    make_meta_select_fn,
)


def test_make_eval_fn_returns_callable():
    async def dummy_score_fn(trace):
        return 1.0

    eval_fn = make_eval_fn(score_fn=dummy_score_fn, concurrency=2)
    assert callable(eval_fn)


def test_make_diagnose_fn_returns_callable():
    fn = make_diagnose_fn(
        task_description="test task",
        rubric_criteria=["accuracy"],
    )
    assert callable(fn)


def test_make_meta_select_fn_returns_callable():
    fn = make_meta_select_fn()
    assert callable(fn)
