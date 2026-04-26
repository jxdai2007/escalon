"""Unit tests for src/escalon/bakeoff/intent_expander.py.
LLM is mocked — we only verify the prompt shape and parsing of structured output."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from escalon.bakeoff.intent_expander import expand_intent_to_tasks
from escalon.eval.openrouter_client import ChatResult


def _chat_returning(content: str) -> AsyncMock:
    """Build a mock OpenRouterClient.chat that returns a ChatResult."""
    return AsyncMock(return_value=ChatResult(
        content=content, tokens_in=0, tokens_out=0, model="mock"
    ))


@pytest.mark.asyncio
async def test_expander_returns_n_tasks_with_inferred_rubric():
    fake_payload = json.dumps({
        "rubric": {"criteria": [
            {"name": "humor", "description": "is it funny", "weight": 0.5},
            {"name": "darkness", "description": "no cruelty", "weight": 0.5},
        ]},
        "tasks": [
            {"title": "Office life", "input": "the printer", "ideal_output": None},
            {"title": "Mondays", "input": "monday morning", "ideal_output": None},
            {"title": "Coffee", "input": "decaf", "ideal_output": None},
        ],
    })

    client = MagicMock()
    client.chat = _chat_returning(fake_payload)

    tasks = await expand_intent_to_tasks(
        description="dark humor jokes",
        values_text="brevity, no cruelty",
        n=3,
        client=client,
    )

    assert len(tasks) == 3
    assert tasks[0].title == "Office life"
    assert tasks[0].task_type == "creative"
    assert tasks[0].ideal_output_source == "llm"
    assert tasks[0].rubric.criteria[0].name == "humor"
    assert tasks[0].source_files == []
    assert tasks[0].accepted is True
    # All tasks share the same inferred rubric.
    assert tasks[1].rubric == tasks[0].rubric


@pytest.mark.asyncio
async def test_expander_truncates_to_n_tasks():
    """If LLM returns more than n tasks, expander truncates to n."""
    fake_payload = json.dumps({
        "rubric": {"criteria": [{"name": "q", "description": "x", "weight": 1.0}]},
        "tasks": [
            {"title": f"t{i}", "input": f"i{i}", "ideal_output": None}
            for i in range(10)
        ],
    })

    client = MagicMock()
    client.chat = _chat_returning(fake_payload)

    tasks = await expand_intent_to_tasks(
        description="x", values_text=None, n=3, client=client,
    )
    assert len(tasks) == 3


@pytest.mark.asyncio
async def test_expander_falls_back_when_llm_returns_invalid_json():
    client = MagicMock()
    client.chat = _chat_returning("<not valid json>")

    tasks = await expand_intent_to_tasks(
        description="x", values_text=None, n=2, client=client,
    )

    # On parse failure: return a single placeholder task so the bake-off can
    # still proceed (matches the "never block creation" policy of the wizard).
    assert len(tasks) == 1
    assert tasks[0].title.startswith("FALLBACK")
    assert tasks[0].rubric.criteria[0].name == "quality"


@pytest.mark.asyncio
async def test_expander_falls_back_when_llm_returns_zero_tasks():
    fake_payload = json.dumps({
        "rubric": {"criteria": [{"name": "q", "description": "x", "weight": 1.0}]},
        "tasks": [],
    })
    client = MagicMock()
    client.chat = _chat_returning(fake_payload)

    tasks = await expand_intent_to_tasks(
        description="x", values_text=None, n=3, client=client,
    )
    assert len(tasks) == 1
    assert tasks[0].title.startswith("FALLBACK")
