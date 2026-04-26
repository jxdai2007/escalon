"""Self-contained runtime — no escalon.* deps. Spec §3.3."""
from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch


def _import_runtime_as_orphan():
    """Import runtime.py as if it were standing alone (no `escalon.` package on sys.path).

    This proves the file is self-contained.
    """
    src = Path(__file__).parent.parent.parent / "src/escalon/export/runtime.py"
    spec = importlib.util.spec_from_file_location("orphan_runtime", str(src))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["orphan_runtime"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_runtime_has_no_escalon_imports():
    src = Path(__file__).parent.parent.parent / "src/escalon/export/runtime.py"
    text = src.read_text()
    assert "from escalon" not in text
    assert "import escalon" not in text


def test_runtime_run_single_block_no_strategy():
    rt = _import_runtime_as_orphan()
    spec = {
        "agent_id": "t",
        "archetype": "solo",
        "task_description": "echo input",
        "blocks": [{"id": "draft", "name": "draft",
                    "prompt": "Echo: {input}",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 256, "temperature": 0.0, "meta": {}}],
        "tools": [],
        "meta": {},
    }
    with patch.object(rt, "_call_llm", new=AsyncMock(return_value=("hello", {"tokens_in": 5, "tokens_out": 5, "latency_ms": 10}))):
        out, trace = asyncio.run(rt.run(spec, "world"))
    assert out == "hello"
    assert trace["turns"] == 1


def test_runtime_self_consistency_n_aggregates_majority():
    rt = _import_runtime_as_orphan()
    spec = {
        "agent_id": "t", "archetype": "solo", "task_description": "x",
        "blocks": [{"id": "draft", "name": "draft", "prompt": "p",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 64, "temperature": 0.7,
                    "meta": {"self_consistency_n": 3, "aggregator": "majority"}}],
        "tools": [], "meta": {},
    }
    samples = ["yes", "yes", "no"]
    call_index = {"i": 0}
    async def fake_llm(*a, **kw):
        idx = call_index["i"]; call_index["i"] += 1
        return (samples[idx], {"tokens_in": 1, "tokens_out": 1, "latency_ms": 1})
    with patch.object(rt, "_call_llm", new=fake_llm):
        out, trace = asyncio.run(rt.run(spec, "input"))
    assert out == "yes"
    assert trace["turns"] == 3


def test_runtime_self_refine_loops_until_max():
    rt = _import_runtime_as_orphan()
    spec = {
        "agent_id": "t", "archetype": "solo", "task_description": "x",
        "blocks": [{"id": "draft", "name": "draft", "prompt": "p",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 64, "temperature": 0.0,
                    "meta": {"self_refine_max_iters": 2}}],
        "tools": [], "meta": {},
    }
    # 1: initial draft, 2: reflect iter0 (not ACCEPT), 3: revise iter0,
    # 4: reflect iter1 (ACCEPT → stop)
    outputs = ["v1", "issues found", "v2", "ACCEPT"]
    call_index = {"i": 0}
    async def fake_llm(*a, **kw):
        idx = call_index["i"]; call_index["i"] += 1
        return (outputs[idx], {"tokens_in": 1, "tokens_out": 1, "latency_ms": 1})
    with patch.object(rt, "_call_llm", new=fake_llm):
        out, trace = asyncio.run(rt.run(spec, "input"))
    assert out == "v2"
    assert trace["turns"] >= 2
