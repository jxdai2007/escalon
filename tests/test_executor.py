"""Tests for escalon.agents.executor — meta-flag interpretation with stubbed client."""

from __future__ import annotations

import asyncio

from escalon.agents.base import Block
from escalon.agents.executor import _is_no_issue, execute_block


class StubClient:
    def __init__(self, responses: list[str] | dict[str, list[str]]):
        self.responses = responses
        self.calls: list[dict] = []

    async def complete(self, model, messages, **kwargs):  # noqa: ANN001
        idx = len(self.calls)
        self.calls.append({"model": model, "messages": messages, "kwargs": kwargs})
        if isinstance(self.responses, dict):
            # Match by message content keywords
            content = messages[-1]["content"].lower()
            for key, vals in self.responses.items():
                if key.lower() in content:
                    return vals.pop(0) if isinstance(vals, list) and vals else str(vals)
            return "default"
        return self.responses[idx] if idx < len(self.responses) else self.responses[-1]


def _mk_block(**meta) -> Block:
    return Block(id="b", name="b", prompt="sys", model="m", max_tokens=100, temperature=0.0,
                  meta=meta)


# --- base path ---


def test_base_path_single_call() -> None:
    block = _mk_block()
    client = StubClient(["hello world"])
    res = asyncio.run(execute_block(block, "input", client=client))
    assert res.output == "hello world"
    assert res.meta["path"] == "base"
    assert len(client.calls) == 1


# --- self-consistency ---


def test_self_consistency_n3_runs_3_samples() -> None:
    block = _mk_block(self_consistency_n=3, aggregator="exact_match", temperature_override=0.8)
    client = StubClient(["apple", "apple", "banana"])
    res = asyncio.run(execute_block(block, "input", client=client))
    # exact_match picks majority "apple"
    assert res.output == "apple"
    assert res.meta["n"] == 3
    # 3 sample calls (no LLM aggregation because exact_match is pure)
    assert len(client.calls) == 3
    # Temperature override propagated
    assert client.calls[0]["kwargs"]["temperature"] == 0.8


def test_self_consistency_llm_vote() -> None:
    block = _mk_block(self_consistency_n=2, aggregator="llm_vote")
    # responses: 2 samples then 1 vote call saying "1"
    client = StubClient(["cand A", "cand B", "1"])
    res = asyncio.run(execute_block(block, "input", client=client))
    assert res.output == "cand B"
    assert len(client.calls) == 3  # 2 samples + 1 vote


def test_self_consistency_handles_sample_exception() -> None:
    class FlakyClient:
        def __init__(self):
            self.n = 0
        async def complete(self, *a, **kw):  # noqa: ANN001
            self.n += 1
            if self.n == 2:
                raise RuntimeError("429 rate limit")
            return "ok"

    block = _mk_block(self_consistency_n=3, aggregator="exact_match")
    client = FlakyClient()
    res = asyncio.run(execute_block(block, "input", client=client))
    # Only 2 of 3 succeed; aggregate from the 2
    assert res.output == "ok"
    # Samples list has 3 entries (the failed one marked)
    assert len(res.samples) == 3
    errored = [s for s in res.samples if s.error]
    assert len(errored) == 1


# --- self-refine ---


def test_self_refine_stops_on_ok() -> None:
    block = _mk_block(self_refine_max_iters=3, reflection_prompt="Review.")
    # iter0: output → reflection="OK" → stop
    client = StubClient(["first draft", "OK"])
    res = asyncio.run(execute_block(block, "input", client=client))
    assert res.output == "first draft"
    assert res.meta["ran_iters"] == 0
    assert len(client.calls) == 2  # 1 generate + 1 reflect


def test_self_refine_revises_on_issue() -> None:
    block = _mk_block(self_refine_max_iters=2, reflection_prompt="Review.")
    # iter0: gen → reflect="issue: too short" → revise → reflect="OK" → stop
    client = StubClient([
        "draft 1",                    # initial
        "issue: too short",           # reflection 1
        "draft 2 longer",             # revision 1
        "OK",                          # reflection 2 → stop
    ])
    res = asyncio.run(execute_block(block, "input", client=client))
    assert res.output == "draft 2 longer"
    assert res.iterations == ["draft 1", "draft 2 longer"]
    assert res.meta["ran_iters"] == 1


def test_self_refine_respects_max_iters() -> None:
    block = _mk_block(self_refine_max_iters=1, reflection_prompt="Review.")
    # iter0: gen → reflect="issue" → revise → stop (max_iters=1)
    client = StubClient([
        "draft 1",
        "issue: something",
        "draft 2 revised",
    ])
    res = asyncio.run(execute_block(block, "input", client=client))
    assert res.output == "draft 2 revised"
    assert len(res.iterations) == 2


# --- reflection OK parser ---


def test_is_no_issue_variations() -> None:
    assert _is_no_issue("OK")
    assert _is_no_issue("ok")
    assert _is_no_issue("No issues")
    assert _is_no_issue("Looks good")
    assert _is_no_issue("")
    assert not _is_no_issue("Issue: too verbose")
    assert not _is_no_issue("Problem with the code")
