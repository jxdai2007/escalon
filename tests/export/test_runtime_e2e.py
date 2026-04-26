"""Render → write → import → run end-to-end with mocked LLM."""
import asyncio
import importlib.util
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from escalon.export.codegen import render_python_export


def test_rendered_agent_runs_with_mocked_llm(tmp_path):
    spec = {
        "agent_id": "smoke_v1", "archetype": "solo", "task_description": "echo",
        "blocks": [{"id": "draft", "name": "draft", "prompt": "Echo: {input}",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 64, "temperature": 0.0, "meta": {}}],
        "tools": [], "meta": {},
    }
    body = render_python_export(spec=spec, loop_id="L1", score=0.7, baseline_score=0.5)
    out_file = tmp_path / "smoke.py"
    out_file.write_text(body)

    spec_loader = importlib.util.spec_from_file_location("smoke_agent", str(out_file))
    mod = importlib.util.module_from_spec(spec_loader)
    sys.modules["smoke_agent"] = mod
    spec_loader.loader.exec_module(mod)

    with patch.object(mod, "_call_llm",
                      new=AsyncMock(return_value=("hello world", {"tokens_in": 5, "tokens_out": 10, "latency_ms": 12}))):
        out, trace = asyncio.run(mod.run(mod.SPEC, "anything"))
    assert out == "hello world"
    assert trace["turns"] == 1
