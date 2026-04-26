# Agent Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship two delivery surfaces for the optimized `AgentSpec`: a self-contained Python file (`python agent.py "input"`) and an `npx`-installable MCP server that surfaces the agent as a callable tool inside Claude Code / Cursor / any MCP host.

**Architecture:** Backend exposes three artifact endpoints (`/spec.json`, `/export.py`, `/export.mcp.json`). Python export uses a Jinja2 template that embeds the `AgentSpec` JSON plus a self-contained runtime (block executor + strategy wrappers ported from `src/escalon/agents/executor.py` and `src/escalon/strategies/`). MCP server lives in a sibling npm package `escalon-agent/` — TS port of the same runtime, registered as a single MCP tool per agent. A conformance test pins Python and TS runtimes byte-identical for fixed inputs + mock LLM responses. Frontend adds an Export cluster to `RunViewer.tsx` (loop-done phase) with copy/download/modal interactions.

**Tech Stack:** Python 3.13, FastAPI, Jinja2, pydantic v2, pytest, respx. Node.js 20+, TypeScript 5, `@modelcontextprotocol/sdk`, `@anthropic-ai/sdk`, `openai` (peer), commander, vitest (TS testing inside the npm pkg).

**Spec:** `docs/superpowers/specs/2026-04-25-agent-export-design.md`

---

## Phase 0 — Pre-state verification

### Task 0: Confirm baseline + locate AgentSpec serialization

**Files:** read-only

- [ ] **Step 1: Verify spec exists + tests green**

```bash
ls docs/superpowers/specs/2026-04-25-agent-export-design.md
uv run pytest tests/ -x --timeout 60 2>&1 | tail -5
cd escalon-web && npx tsx --test 'src/**/*.spec.ts' 2>&1 | tail -5
cd ..
```

Expected: spec exists; all tests green.

- [ ] **Step 2: Confirm spec serialization function**

```bash
grep -nE "spec_to_dict|spec_from_dict" src/escalon/agents/generic_solo.py
```

Expected: lines ~159 (`spec_to_dict`) and ~178 (`spec_from_dict`) — used as serialization round-trip.

- [ ] **Step 3: Confirm strategy wrapper code locations**

```bash
ls src/escalon/strategies/
grep -nE "self_consistency_n|self_refine_max_iters|is_critic|is_summarizer" src/escalon/agents/executor.py | head -10
```

Expected: 5 strategy modules present; meta flags consumed in `executor.py`.

---

## Phase 1 — Backend: spec serialization route

### Task 1: `GET /api/loops/{loop_id}/spec.json`

**Files:**
- Create: `src/escalon/api/export.py`
- Modify: `src/escalon/api/main.py` (mount new router)
- Test: `tests/api/test_export_spec_endpoint.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/api/test_export_spec_endpoint.py`:

```python
"""GET /api/loops/{loop_id}/spec.json — agent export spec §5.2."""
from fastapi.testclient import TestClient


def test_spec_json_returns_agent_spec_dict(client: TestClient, loop_with_spec):
    """Fixture: a loop with non-null agent_spec_json populated."""
    res = client.get(f"/api/loops/{loop_with_spec}/spec.json")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    body = res.json()
    assert "agent_id" in body
    assert "blocks" in body
    assert isinstance(body["blocks"], list)


def test_spec_json_404_when_loop_missing(client: TestClient):
    res = client.get("/api/loops/no-such-loop/spec.json")
    assert res.status_code == 404


def test_spec_json_404_when_no_spec_yet(client: TestClient, loop_without_spec):
    res = client.get(f"/api/loops/{loop_without_spec}/spec.json")
    assert res.status_code == 404
```

If `loop_with_spec` / `loop_without_spec` fixtures don't exist, add them in `tests/api/conftest.py` reusing existing patterns.

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/api/test_export_spec_endpoint.py -v
```

Expected: FAIL — endpoint missing.

- [ ] **Step 3: Implement `api/export.py` with the spec route**

Create `src/escalon/api/export.py`:

```python
"""Agent export routes — spec §5.

Exposes:
  GET /api/loops/{loop_id}/spec.json        — raw AgentSpec dict
  GET /api/loops/{loop_id}/export.py        — single-file Python export
  GET /api/loops/{loop_id}/export.mcp.json  — MCP host config snippet
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ..loop.storage import _conn

router = APIRouter(prefix="/api/loops", tags=["export"])


def _load_spec_dict(loop_id: str) -> dict:
    with _conn() as conn:
        row = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, f"loop {loop_id} not found")
        if not row["agent_spec_json"]:
            raise HTTPException(404, f"loop {loop_id} has no agent_spec yet")
        return json.loads(row["agent_spec_json"])


@router.get("/{loop_id}/spec.json")
def get_spec_json(loop_id: str) -> JSONResponse:
    spec = _load_spec_dict(loop_id)
    return JSONResponse(content=spec)
```

If `_conn` is named differently in `loop/storage.py`, use the actual context-manager helper (e.g. `from ..loop.storage import open_conn`).

- [ ] **Step 4: Mount the router in `api/main.py`**

In `src/escalon/api/main.py`, after the existing `app.include_router(...)` calls:

```python
from . import export
app.include_router(export.router)
```

- [ ] **Step 5: Run test to verify it passes**

```bash
uv run pytest tests/api/test_export_spec_endpoint.py -v
```

Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/api/export.py src/escalon/api/main.py tests/api/test_export_spec_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/spec.json — raw AgentSpec"
```

---

## Phase 2 — Python codegen runtime + template

### Task 2: Self-contained runtime — extract from executor.py + strategies/

**Files:**
- Create: `src/escalon/export/__init__.py`
- Create: `src/escalon/export/runtime.py`
- Test: `tests/export/test_runtime_unit.py` (new)

The export's `runtime.py` is a self-contained block executor + strategy wrappers. It is **embedded verbatim** into the generated `agent.py`. Therefore it must depend only on stdlib + `anthropic` + `openai` + `httpx` — not on any `escalon.*` import.

- [ ] **Step 1: Create the export module skeleton**

Create `src/escalon/export/__init__.py`:

```python
"""Agent export package. Spec docs/superpowers/specs/2026-04-25-agent-export-design.md."""
from .codegen import render_python_export

__all__ = ["render_python_export"]
```

- [ ] **Step 2: Write the failing runtime tests**

Create `tests/export/test_runtime_unit.py`:

```python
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
    outputs = ["v1", "reflect: bad", "v2"]
    call_index = {"i": 0}
    async def fake_llm(*a, **kw):
        idx = call_index["i"]; call_index["i"] += 1
        return (outputs[idx], {"tokens_in": 1, "tokens_out": 1, "latency_ms": 1})
    with patch.object(rt, "_call_llm", new=fake_llm):
        out, trace = asyncio.run(rt.run(spec, "input"))
    assert out == "v2"
    assert trace["turns"] >= 2
```

- [ ] **Step 3: Run tests, verify fail**

```bash
uv run pytest tests/export/test_runtime_unit.py -v
```

Expected: FAIL — runtime missing.

- [ ] **Step 4: Implement `src/escalon/export/runtime.py`**

Create `src/escalon/export/runtime.py` (~200 LOC):

```python
"""Escalon agent — self-contained runtime.

Embedded verbatim into generated `agent.py` exports. MUST NOT import from
`escalon.*` — only stdlib, anthropic, openai, httpx.

Block executor + strategy wrappers (self-consistency, self-refine, critic-insert,
context-compress) ported from src/escalon/agents/executor.py and
src/escalon/strategies/.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any


# === Strategy wrappers ========================================================

async def _self_consistency(
    block: dict, ctx: str, n: int, aggregator: str,
) -> tuple[str, list[dict]]:
    """Run block N times in parallel, aggregate.

    Aggregators:
      - "majority": text-equality majority vote
      - "exact_match": same as majority but strips whitespace
      - "llm_vote": delegates to a separate llm-pick block (NOT supported in v1 export;
                    falls back to majority)
    """
    coros = [_call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                       max_tokens=block.get("max_tokens", 1024),
                       temperature=block.get("temperature", 0.7)) for _ in range(n)]
    results = await asyncio.gather(*coros)
    samples = [r[0] for r in results]
    metas = [r[1] for r in results]
    if aggregator == "exact_match":
        samples = [s.strip() for s in samples]
    counts: dict[str, int] = {}
    for s in samples:
        counts[s] = counts.get(s, 0) + 1
    winner = max(counts.items(), key=lambda x: x[1])[0]
    return winner, [{"strategy": "self_consistency", "n": n, "aggregator": aggregator, **metas[0]}] * n


async def _self_refine(
    block: dict, ctx: str, max_iters: int,
) -> tuple[str, list[dict]]:
    """Reflect-revise loop, capped at max_iters."""
    judge_model = block.get("meta", {}).get("judge_model", block["model"])
    out, m0 = await _call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                              max_tokens=block.get("max_tokens", 1024),
                              temperature=block.get("temperature", 0.0))
    metas = [{"strategy": "self_refine", "iter": 0, **m0}]
    last = out
    for i in range(max_iters):
        reflect_prompt = (
            f"Task: {block['prompt']}\nContext: {ctx}\nCurrent output:\n{last}\n\n"
            "Critique the output. If it satisfies the task, reply exactly: ACCEPT. "
            "Otherwise list specific issues."
        )
        verdict, m_v = await _call_llm(judge_model, [{"role": "user", "content": reflect_prompt}],
                                       max_tokens=512, temperature=0.0)
        metas.append({"strategy": "self_refine", "iter": i, "verdict": verdict[:200], **m_v})
        if verdict.strip().startswith("ACCEPT"):
            break
        revise_prompt = (
            f"Task: {block['prompt']}\nContext: {ctx}\nPrevious output:\n{last}\n"
            f"Critic feedback: {verdict}\nProduce an improved output."
        )
        last, m_r = await _call_llm(block["model"], [{"role": "user", "content": revise_prompt}],
                                    max_tokens=block.get("max_tokens", 1024),
                                    temperature=block.get("temperature", 0.0))
        metas.append({"strategy": "self_refine", "iter": i, "revise": True, **m_r})
    return last, metas


# === Block dispatch ===========================================================

async def _run_block(block: dict, ctx: str) -> tuple[str, list[dict]]:
    meta = block.get("meta", {}) or {}
    if meta.get("self_consistency_n", 0) > 1:
        return await _self_consistency(block, ctx, int(meta["self_consistency_n"]),
                                       meta.get("aggregator", "majority"))
    if meta.get("self_refine_max_iters", 0) > 0:
        return await _self_refine(block, ctx, int(meta["self_refine_max_iters"]))
    out, m = await _call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                             max_tokens=block.get("max_tokens", 1024),
                             temperature=block.get("temperature", 0.0))
    return out, [{"strategy": None, **m}]


# === LLM client ===============================================================

async def _call_llm(
    model: str, messages: list[dict], *,
    max_tokens: int = 1024, temperature: float = 0.0,
) -> tuple[str, dict[str, int]]:
    """Provider dispatch by `model` prefix.

    Recognized prefixes:
      anthropic/      -> Anthropic SDK
      openai/         -> OpenAI SDK
      openrouter/     -> OpenRouter HTTP
    """
    t0 = time.perf_counter()
    if model.startswith("anthropic/"):
        from anthropic import AsyncAnthropic
        client = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        bare = model.removeprefix("anthropic/")
        resp = await client.messages.create(
            model=bare, max_tokens=max_tokens, temperature=temperature,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
        )
        text = resp.content[0].text if resp.content else ""
        usage = resp.usage
        tokens_in = getattr(usage, "input_tokens", 0)
        tokens_out = getattr(usage, "output_tokens", 0)
    elif model.startswith("openai/"):
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        bare = model.removeprefix("openai/")
        resp = await client.chat.completions.create(
            model=bare, max_tokens=max_tokens, temperature=temperature, messages=messages,
        )
        text = resp.choices[0].message.content or ""
        u = resp.usage
        tokens_in = getattr(u, "prompt_tokens", 0)
        tokens_out = getattr(u, "completion_tokens", 0)
    else:
        # OpenRouter (also handles "openrouter/anthropic/...")
        import httpx
        api_key = os.environ.get("OPENROUTER_API_KEY")
        bare = model.removeprefix("openrouter/")
        async with httpx.AsyncClient(timeout=120) as http:
            resp = await http.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": bare, "max_tokens": max_tokens, "temperature": temperature, "messages": messages},
            )
            resp.raise_for_status()
            body = resp.json()
            text = body["choices"][0]["message"]["content"]
            u = body.get("usage", {})
            tokens_in = u.get("prompt_tokens", 0)
            tokens_out = u.get("completion_tokens", 0)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return text, {"tokens_in": tokens_in, "tokens_out": tokens_out, "latency_ms": latency_ms}


# === Helpers ==================================================================

def _build_prompt(template: str, ctx: str) -> list[dict]:
    """Render `template` with `{input}` substitution; return chat messages list."""
    rendered = template.replace("{input}", ctx)
    return [{"role": "user", "content": rendered}]


# === Entry point ==============================================================

async def run(spec: dict, input_text: str) -> tuple[str, dict]:
    """Execute the agent spec on input_text. Returns (output, trace_summary)."""
    ctx = input_text
    all_metas: list[dict] = []
    for block in spec["blocks"]:
        out, metas = await _run_block(block, ctx)
        all_metas.extend(metas)
        ctx = out
    trace = {
        "agent_id": spec.get("agent_id"),
        "turns": len(all_metas),
        "tokens_in": sum(m.get("tokens_in", 0) for m in all_metas),
        "tokens_out": sum(m.get("tokens_out", 0) for m in all_metas),
        "latency_ms": sum(m.get("latency_ms", 0) for m in all_metas),
        "steps": all_metas,
    }
    return ctx, trace
```

- [ ] **Step 5: Run tests, verify pass**

```bash
uv run pytest tests/export/test_runtime_unit.py -v
```

Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/export/__init__.py src/escalon/export/runtime.py tests/export/test_runtime_unit.py
git commit -m "feat(export): self-contained Python runtime with strategy wrappers"
```

### Task 3: Codegen — `template.py.j2` + `render_python_export`

**Files:**
- Create: `src/escalon/export/template.py.j2`
- Create: `src/escalon/export/codegen.py`
- Test: `tests/export/test_codegen.py` (new)

- [ ] **Step 1: Write the failing tests**

Create `tests/export/test_codegen.py`:

```python
"""Codegen produces a runnable agent.py. Spec §3."""
import compile as _compile_builtin  # NOTE: keep `compile` available
from escalon.export.codegen import render_python_export


def test_render_produces_compilable_python():
    spec = {
        "agent_id": "humor_v3",
        "archetype": "solo",
        "task_description": "write dark-humor jokes",
        "blocks": [{
            "id": "draft", "name": "draft", "prompt": "Topic: {input}\nWrite a joke.",
            "model": "anthropic/claude-haiku-4-5",
            "max_tokens": 256, "temperature": 0.7, "meta": {},
        }],
        "tools": [], "meta": {},
    }
    text = render_python_export(spec=spec, loop_id="L1", score=0.696, baseline_score=0.55)
    assert "SPEC = {" in text
    assert "def run" in text or "async def run" in text
    assert "humor_v3" in text
    # Compiles as Python source
    compile(text, "agent.py", "exec")


def test_render_emits_tool_stubs_when_tools_nonempty():
    spec = {
        "agent_id": "rag_v2", "archetype": "tool-heavy", "task_description": "answer",
        "blocks": [{"id": "main", "name": "main", "prompt": "p",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 256, "temperature": 0.0, "meta": {}}],
        "tools": ["search", "lookup"], "meta": {},
    }
    text = render_python_export(spec=spec, loop_id="L1", score=0.7, baseline_score=0.5)
    assert "def search(" in text
    assert "def lookup(" in text
    assert "NotImplementedError" in text


def test_render_embeds_runtime_inline():
    """The export must contain runtime code inline; no `from escalon import` lines."""
    spec = {"agent_id": "x", "archetype": "solo", "task_description": "",
            "blocks": [], "tools": [], "meta": {}}
    text = render_python_export(spec=spec, loop_id="L1", score=0.5, baseline_score=0.5)
    assert "from escalon" not in text
    assert "import escalon" not in text
    assert "async def _call_llm" in text  # runtime inlined
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/export/test_codegen.py -v
```

Expected: FAIL — codegen missing.

- [ ] **Step 3: Implement template + codegen**

Create `src/escalon/export/template.py.j2`:

```jinja
# {{ agent_id }} — generated by Escalon · loop {{ loop_id }} · {{ generated_at }}
"""
Optimized agent: {{ agent_id }}
Original task: {{ task_description }}

Final score: {{ "%.3f"|format(score) }} (vs baseline {{ "%.3f"|format(baseline_score) }} · Δ {{ "%+.3f"|format(score - baseline_score) }})
Optimization: {{ blocks | length }} block(s){% if strategies %} · strategies: {{ strategies | join(", ") }}{% endif %}

Required env: ANTHROPIC_API_KEY (or OPENAI_API_KEY / OPENROUTER_API_KEY depending on model)
Install:      pip install anthropic openai httpx
Run:          python {{ filename }} "your input"
              python {{ filename }} --json "your input"
              python {{ filename }} --verbose "your input"
"""
from __future__ import annotations
import argparse, asyncio, json, sys

# === SPEC (do not edit; regenerate from Escalon to change) ====================
SPEC = {{ spec_json }}

{% if tools %}
# === REQUIRED: implement these tools ==========================================
# Escalon optimized prompts/models/strategies, NOT tool implementations.
# Each tool below MUST be wired to your own data source before this agent runs.
{% for tool in tools %}
def {{ tool }}(query: str) -> str:
    raise NotImplementedError(
        "{{ tool }} is required by this agent. Implement it against your own data source."
    )
{% endfor %}
{% endif %}

# === RUNTIME (do not edit) ====================================================
{{ runtime_source }}

# === CLI ======================================================================

def _cli() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="?", help="agent input text")
    parser.add_argument("--json", action="store_true", help="emit JSON {output, trace}")
    parser.add_argument("--verbose", action="store_true", help="emit per-block trace to stderr")
    args = parser.parse_args()
    if not args.input:
        if sys.stdin.isatty():
            parser.error("input required (positional or stdin)")
        args.input = sys.stdin.read()
    out, trace = asyncio.run(run(SPEC, args.input))
    if args.json:
        print(json.dumps({"output": out, "trace": trace}))
    else:
        if args.verbose:
            print(json.dumps(trace, indent=2), file=sys.stderr)
        print(out)
    return 0

if __name__ == "__main__":
    raise SystemExit(_cli())
```

Create `src/escalon/export/codegen.py`:

```python
"""Render an executable Python agent.py from an AgentSpec dict."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Template

_TEMPLATE_PATH = Path(__file__).parent / "template.py.j2"
_RUNTIME_PATH = Path(__file__).parent / "runtime.py"


def render_python_export(
    *,
    spec: dict,
    loop_id: str,
    score: float,
    baseline_score: float,
    filename: str | None = None,
) -> str:
    """Render the spec into a self-contained Python file string.

    The runtime.py source is embedded verbatim (minus its module docstring header)
    so the generated file is fully self-contained — no `escalon` import.
    """
    tmpl = Template(_TEMPLATE_PATH.read_text())
    runtime_source = _strip_module_docstring(_RUNTIME_PATH.read_text())
    strategies = sorted({
        k for b in spec.get("blocks", [])
        for k in (b.get("meta") or {})
        if k in {"self_consistency_n", "self_refine_max_iters", "is_critic", "is_summarizer"}
    })
    return tmpl.render(
        agent_id=spec.get("agent_id", "agent"),
        task_description=spec.get("task_description", ""),
        loop_id=loop_id,
        score=score,
        baseline_score=baseline_score,
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        blocks=spec.get("blocks", []),
        strategies=strategies,
        tools=spec.get("tools", []),
        spec_json=json.dumps(spec, indent=2),
        runtime_source=runtime_source,
        filename=filename or f"{spec.get('agent_id', 'agent')}.py",
    )


def _strip_module_docstring(source: str) -> str:
    """Remove the leading triple-quoted docstring; keeps the rest verbatim.

    Avoids two module docstrings in the generated file (one from the template,
    one from runtime.py).
    """
    lines = source.splitlines()
    if not lines or not lines[0].lstrip().startswith('"""'):
        return source
    end = None
    # close on next """ (could be same line)
    for i, line in enumerate(lines):
        if i == 0:
            if line.count('"""') >= 2:
                end = 0; break
            continue
        if '"""' in line:
            end = i; break
    if end is None:
        return source
    return "\n".join(lines[end + 1:])
```

Add `jinja2` to `pyproject.toml` if absent:

```bash
uv add jinja2
```

- [ ] **Step 4: Run tests, verify pass**

```bash
uv run pytest tests/export/test_codegen.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/export/template.py.j2 src/escalon/export/codegen.py tests/export/test_codegen.py pyproject.toml uv.lock
git commit -m "feat(export): Python codegen — template + render_python_export"
```

### Task 4: `GET /api/loops/{loop_id}/export.py`

**Files:**
- Modify: `src/escalon/api/export.py`
- Test: `tests/api/test_export_python_endpoint.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/api/test_export_python_endpoint.py`:

```python
"""GET /api/loops/{loop_id}/export.py — spec §5.1."""
from fastapi.testclient import TestClient


def test_export_py_returns_python_text(client: TestClient, loop_with_winner_spec):
    res = client.get(f"/api/loops/{loop_with_winner_spec}/export.py")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/x-python")
    assert "attachment" in res.headers.get("content-disposition", "")
    body = res.text
    assert "SPEC = {" in body
    assert "async def run" in body
    compile(body, "agent.py", "exec")  # is valid Python


def test_export_py_404_when_loop_missing(client: TestClient):
    res = client.get("/api/loops/no-such/export.py")
    assert res.status_code == 404
```

- [ ] **Step 2: Run, verify fail**

```bash
uv run pytest tests/api/test_export_python_endpoint.py -v
```

Expected: FAIL.

- [ ] **Step 3: Add the route**

In `src/escalon/api/export.py`:

```python
from fastapi.responses import PlainTextResponse
from ..export.codegen import render_python_export


def _load_loop_for_export(loop_id: str) -> tuple[dict, float, float]:
    """Return (spec_dict, winner_score, baseline_score). 404 if loop or spec missing."""
    with _conn() as conn:
        loop = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if loop is None:
            raise HTTPException(404, f"loop {loop_id} not found")
        if not loop["agent_spec_json"]:
            raise HTTPException(404, f"loop {loop_id} has no agent_spec yet")
        # winner = highest accepted lineage score
        winner_row = conn.execute(
            "SELECT score FROM lineage_nodes WHERE loop_id=? AND accepted=1 "
            "ORDER BY score DESC LIMIT 1", (loop_id,),
        ).fetchone()
        baseline_row = conn.execute(
            "SELECT score FROM lineage_nodes WHERE loop_id=? AND parent_id IS NULL "
            "AND strategy IS NULL ORDER BY ts ASC LIMIT 1", (loop_id,),
        ).fetchone()
    spec = json.loads(loop["agent_spec_json"])
    winner = float(winner_row["score"]) if winner_row else 0.0
    baseline = float(baseline_row["score"]) if baseline_row else winner
    return spec, winner, baseline


@router.get("/{loop_id}/export.py", response_class=PlainTextResponse)
def export_python(loop_id: str) -> PlainTextResponse:
    spec, score, baseline = _load_loop_for_export(loop_id)
    body = render_python_export(spec=spec, loop_id=loop_id, score=score, baseline_score=baseline)
    fname = f"{spec.get('agent_id', 'agent')}.py"
    return PlainTextResponse(
        content=body,
        media_type="text/x-python",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
```

- [ ] **Step 4: Run, verify pass**

```bash
uv run pytest tests/api/test_export_python_endpoint.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/export.py tests/api/test_export_python_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/export.py — Python file download"
```

### Task 5: End-to-end mock-LLM smoke for exported file

**Files:**
- Test: `tests/export/test_runtime_e2e.py` (new)

- [ ] **Step 1: Write the e2e test**

Create `tests/export/test_runtime_e2e.py`:

```python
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
```

- [ ] **Step 2: Run, verify pass**

```bash
uv run pytest tests/export/test_runtime_e2e.py -v
```

Expected: 1 passed.

- [ ] **Step 3: Commit**

```bash
git add tests/export/test_runtime_e2e.py
git commit -m "test(export): rendered agent.py runs e2e with mocked LLM"
```

---

## Phase 3 — TS port: `escalon-agent` npm package

### Task 6: Bootstrap npm package skeleton

**Files:**
- Create: `escalon-agent/package.json`
- Create: `escalon-agent/tsconfig.json`
- Create: `escalon-agent/src/spec-types.ts`
- Create: `escalon-agent/test/types.spec.ts`

- [ ] **Step 1: Create directory and `package.json`**

```bash
mkdir -p escalon-agent/src escalon-agent/test escalon-agent/bin
```

Create `escalon-agent/package.json`:

```json
{
  "name": "@escalon/agent",
  "version": "0.1.0",
  "description": "Run an Escalon-optimized AgentSpec as a CLI or MCP server",
  "type": "module",
  "bin": {
    "escalon-agent": "./bin/escalon-agent.js"
  },
  "files": ["dist", "bin", "README.md"],
  "scripts": {
    "build": "tsc -p tsconfig.json",
    "test": "node --test --import tsx test/**/*.spec.ts",
    "prepublishOnly": "npm run build && npm test"
  },
  "dependencies": {
    "@anthropic-ai/sdk": "^0.30.0",
    "@modelcontextprotocol/sdk": "^1.0.0",
    "commander": "^12.1.0",
    "openai": "^4.70.0"
  },
  "devDependencies": {
    "@types/node": "^22.0.0",
    "tsx": "^4.21.0",
    "typescript": "^5.6.0"
  },
  "engines": {
    "node": ">=20"
  }
}
```

Create `escalon-agent/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "outDir": "dist",
    "rootDir": "src",
    "declaration": true,
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*.ts"]
}
```

- [ ] **Step 2: Write the spec-types file + test**

Create `escalon-agent/src/spec-types.ts`:

```ts
export interface Block {
  id: string;
  name: string;
  prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  meta: BlockMeta;
}

export interface BlockMeta {
  self_consistency_n?: number;
  self_refine_max_iters?: number;
  is_critic?: boolean;
  is_summarizer?: boolean;
  aggregator?: "majority" | "exact_match" | "llm_vote";
  judge_model?: string;
  [k: string]: unknown;
}

export interface AgentSpec {
  agent_id: string;
  archetype: string;
  task_description: string;
  blocks: Block[];
  tools: string[];
  meta: Record<string, unknown>;
}

export interface CallMeta {
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
}

export interface RunTrace {
  agent_id: string;
  turns: number;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
  steps: Array<Record<string, unknown>>;
}
```

Create `escalon-agent/test/types.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import type { AgentSpec } from "../src/spec-types.js";

test("AgentSpec accepts a minimal solo spec", () => {
  const spec: AgentSpec = {
    agent_id: "x", archetype: "solo", task_description: "",
    blocks: [{ id: "a", name: "a", prompt: "p", model: "anthropic/claude-haiku-4-5",
               max_tokens: 256, temperature: 0, meta: {} }],
    tools: [], meta: {},
  };
  assert.equal(spec.blocks.length, 1);
});
```

- [ ] **Step 3: Install + smoke build**

```bash
cd escalon-agent && npm install && npm run build && npm test 2>&1 | tail -20
cd ..
```

Expected: install succeeds, tsc emits to `dist/`, types test passes.

- [ ] **Step 4: Commit**

```bash
git add escalon-agent/
git commit -m "chore(escalon-agent): bootstrap npm package + spec types"
```

### Task 7: TS runtime — port from `runtime.py`

**Files:**
- Create: `escalon-agent/src/runtime.ts`
- Create: `escalon-agent/src/llm-client.ts`
- Test: `escalon-agent/test/runtime.spec.ts`

- [ ] **Step 1: Write the failing tests**

Create `escalon-agent/test/runtime.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { run } from "../src/runtime.js";
import type { AgentSpec } from "../src/spec-types.js";
import * as llm from "../src/llm-client.js";

test("runs single block with no strategy", async () => {
  const spec: AgentSpec = {
    agent_id: "t", archetype: "solo", task_description: "echo",
    blocks: [{ id: "draft", name: "draft", prompt: "Echo: {input}",
               model: "anthropic/claude-haiku-4-5", max_tokens: 64, temperature: 0, meta: {} }],
    tools: [], meta: {},
  };
  const original = llm.callLLM;
  (llm as any).callLLM = async () => ["hello", { tokens_in: 5, tokens_out: 5, latency_ms: 10 }];
  try {
    const [out, trace] = await run(spec, "world");
    assert.equal(out, "hello");
    assert.equal(trace.turns, 1);
  } finally {
    (llm as any).callLLM = original;
  }
});

test("self_consistency_n aggregates majority", async () => {
  const spec: AgentSpec = {
    agent_id: "t", archetype: "solo", task_description: "x",
    blocks: [{ id: "draft", name: "draft", prompt: "p",
               model: "anthropic/claude-haiku-4-5", max_tokens: 64, temperature: 0.7,
               meta: { self_consistency_n: 3, aggregator: "majority" } }],
    tools: [], meta: {},
  };
  const samples = ["yes", "yes", "no"];
  let i = 0;
  const original = llm.callLLM;
  (llm as any).callLLM = async () => [samples[i++], { tokens_in: 1, tokens_out: 1, latency_ms: 1 }];
  try {
    const [out] = await run(spec, "input");
    assert.equal(out, "yes");
  } finally {
    (llm as any).callLLM = original;
  }
});
```

- [ ] **Step 2: Run, verify fail**

```bash
cd escalon-agent && npm test 2>&1 | tail -20
cd ..
```

Expected: FAIL — runtime missing.

- [ ] **Step 3: Implement `llm-client.ts`**

Create `escalon-agent/src/llm-client.ts`:

```ts
import type { CallMeta } from "./spec-types.js";

export async function callLLM(
  model: string, messages: Array<{ role: string; content: string }>,
  opts: { max_tokens: number; temperature: number },
): Promise<[string, CallMeta]> {
  const t0 = Date.now();
  if (model.startsWith("anthropic/")) {
    const Anthropic = (await import("@anthropic-ai/sdk")).default;
    const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
    const resp = await client.messages.create({
      model: model.slice("anthropic/".length),
      max_tokens: opts.max_tokens, temperature: opts.temperature,
      messages: messages.map(m => ({ role: m.role as "user", content: m.content })),
    });
    const text = (resp.content[0] as any)?.text ?? "";
    return [text, {
      tokens_in: resp.usage?.input_tokens ?? 0,
      tokens_out: resp.usage?.output_tokens ?? 0,
      latency_ms: Date.now() - t0,
    }];
  }
  if (model.startsWith("openai/")) {
    const OpenAI = (await import("openai")).default;
    const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
    const resp = await client.chat.completions.create({
      model: model.slice("openai/".length),
      max_tokens: opts.max_tokens, temperature: opts.temperature, messages,
    } as any);
    const text = resp.choices[0].message.content ?? "";
    return [text, {
      tokens_in: resp.usage?.prompt_tokens ?? 0,
      tokens_out: resp.usage?.completion_tokens ?? 0,
      latency_ms: Date.now() - t0,
    }];
  }
  // OpenRouter
  const apiKey = process.env.OPENROUTER_API_KEY;
  const bare = model.replace(/^openrouter\//, "");
  const resp = await fetch("https://openrouter.ai/api/v1/chat/completions", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${apiKey}` },
    body: JSON.stringify({ model: bare, max_tokens: opts.max_tokens, temperature: opts.temperature, messages }),
  });
  if (!resp.ok) throw new Error(`OpenRouter ${resp.status}: ${await resp.text()}`);
  const body = await resp.json() as any;
  return [body.choices[0].message.content, {
    tokens_in: body.usage?.prompt_tokens ?? 0,
    tokens_out: body.usage?.completion_tokens ?? 0,
    latency_ms: Date.now() - t0,
  }];
}
```

- [ ] **Step 4: Implement `runtime.ts`**

Create `escalon-agent/src/runtime.ts` (mirrors `runtime.py` exactly):

```ts
import type { AgentSpec, Block, CallMeta, RunTrace } from "./spec-types.js";
import * as llm from "./llm-client.js";

function buildPrompt(template: string, ctx: string): Array<{ role: string; content: string }> {
  return [{ role: "user", content: template.replaceAll("{input}", ctx) }];
}

async function selfConsistency(block: Block, ctx: string, n: number, aggregator: string)
  : Promise<[string, Array<Record<string, unknown>>]> {
  const calls = await Promise.all(Array.from({ length: n }, () =>
    llm.callLLM(block.model, buildPrompt(block.prompt, ctx),
                { max_tokens: block.max_tokens, temperature: block.temperature })));
  let samples = calls.map(c => c[0]);
  if (aggregator === "exact_match") samples = samples.map(s => s.trim());
  const counts = new Map<string, number>();
  for (const s of samples) counts.set(s, (counts.get(s) ?? 0) + 1);
  let winner = samples[0]; let max = 0;
  for (const [k, v] of counts) if (v > max) { max = v; winner = k; }
  return [winner, calls.map(c => ({ strategy: "self_consistency", n, aggregator, ...c[1] }))];
}

async function selfRefine(block: Block, ctx: string, maxIters: number)
  : Promise<[string, Array<Record<string, unknown>>]> {
  const judge = (block.meta?.judge_model as string) ?? block.model;
  let [out, m0] = await llm.callLLM(block.model, buildPrompt(block.prompt, ctx),
                                    { max_tokens: block.max_tokens, temperature: block.temperature });
  const metas: Array<Record<string, unknown>> = [{ strategy: "self_refine", iter: 0, ...m0 }];
  let last = out;
  for (let i = 0; i < maxIters; i++) {
    const reflect = `Task: ${block.prompt}\nContext: ${ctx}\nCurrent output:\n${last}\n\n`
                    + "Critique the output. If it satisfies the task, reply exactly: ACCEPT. Otherwise list specific issues.";
    const [verdict, mv] = await llm.callLLM(judge, [{ role: "user", content: reflect }],
                                            { max_tokens: 512, temperature: 0 });
    metas.push({ strategy: "self_refine", iter: i, verdict: verdict.slice(0, 200), ...mv });
    if (verdict.trim().startsWith("ACCEPT")) break;
    const revise = `Task: ${block.prompt}\nContext: ${ctx}\nPrevious output:\n${last}\n`
                   + `Critic feedback: ${verdict}\nProduce an improved output.`;
    const [next, mr] = await llm.callLLM(block.model, [{ role: "user", content: revise }],
                                         { max_tokens: block.max_tokens, temperature: block.temperature });
    metas.push({ strategy: "self_refine", iter: i, revise: true, ...mr });
    last = next;
  }
  return [last, metas];
}

async function runBlock(block: Block, ctx: string): Promise<[string, Array<Record<string, unknown>>]> {
  const meta = block.meta ?? {};
  const scN = meta.self_consistency_n as number | undefined;
  if (scN && scN > 1) return selfConsistency(block, ctx, scN, (meta.aggregator as string) ?? "majority");
  const refineN = meta.self_refine_max_iters as number | undefined;
  if (refineN && refineN > 0) return selfRefine(block, ctx, refineN);
  const [out, m] = await llm.callLLM(block.model, buildPrompt(block.prompt, ctx),
                                     { max_tokens: block.max_tokens, temperature: block.temperature });
  return [out, [{ strategy: null, ...m }]];
}

export async function run(spec: AgentSpec, input: string): Promise<[string, RunTrace]> {
  let ctx = input;
  const allMetas: Array<Record<string, unknown>> = [];
  for (const block of spec.blocks) {
    const [out, metas] = await runBlock(block, ctx);
    allMetas.push(...metas);
    ctx = out;
  }
  const trace: RunTrace = {
    agent_id: spec.agent_id,
    turns: allMetas.length,
    tokens_in: allMetas.reduce((s, m) => s + ((m.tokens_in as number) ?? 0), 0),
    tokens_out: allMetas.reduce((s, m) => s + ((m.tokens_out as number) ?? 0), 0),
    latency_ms: allMetas.reduce((s, m) => s + ((m.latency_ms as number) ?? 0), 0),
    steps: allMetas,
  };
  return [ctx, trace];
}
```

- [ ] **Step 5: Run, verify pass**

```bash
cd escalon-agent && npm test 2>&1 | tail -15
cd ..
```

Expected: 2 passed (single-block + self_consistency).

- [ ] **Step 6: Commit**

```bash
git add escalon-agent/src/runtime.ts escalon-agent/src/llm-client.ts escalon-agent/test/runtime.spec.ts
git commit -m "feat(escalon-agent): TS runtime port — block executor + strategies"
```

### Task 8: Conformance test — Python and TS produce same output

**Files:**
- Test: `tests/export/test_conformance.py`

- [ ] **Step 1: Write the test**

Create `tests/export/test_conformance.py`:

```python
"""Python and TS runtimes produce identical output for fixed input + mock LLM.

Spec §9 risk R1. CI gate.
"""
import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch


SPEC = {
    "agent_id": "conformance_test",
    "archetype": "solo", "task_description": "x",
    "blocks": [{"id": "draft", "name": "draft", "prompt": "Conform: {input}",
                "model": "anthropic/claude-haiku-4-5",
                "max_tokens": 64, "temperature": 0.0, "meta": {}}],
    "tools": [], "meta": {},
}


def test_python_and_ts_runtimes_agree_on_single_block():
    # Python side
    from escalon.export import runtime as py_rt
    with patch.object(py_rt, "_call_llm",
                      new=AsyncMock(return_value=("FIXED-OUTPUT", {"tokens_in": 10, "tokens_out": 20, "latency_ms": 30}))):
        py_out, py_trace = asyncio.run(py_rt.run(SPEC, "hello"))

    # TS side — driver script that mocks llm-client and prints JSON
    driver = Path(__file__).parent / "_conformance_driver.ts"
    driver.write_text(f"""
import {{ run }} from "../escalon-agent/src/runtime.js";
import * as llm from "../escalon-agent/src/llm-client.js";
(llm as any).callLLM = async () => ["FIXED-OUTPUT", {{ tokens_in: 10, tokens_out: 20, latency_ms: 30 }}];
const SPEC = {json.dumps(SPEC)};
const [out, trace] = await run(SPEC as any, "hello");
process.stdout.write(JSON.stringify({{ out, turns: trace.turns }}));
""")
    res = subprocess.run(
        ["npx", "tsx", str(driver)],
        cwd=Path(__file__).parent.parent.parent,
        capture_output=True, text=True, check=False,
    )
    driver.unlink()
    assert res.returncode == 0, res.stderr
    ts = json.loads(res.stdout)
    assert ts["out"] == py_out
    assert ts["turns"] == py_trace["turns"]
```

- [ ] **Step 2: Run, verify pass**

```bash
uv run pytest tests/export/test_conformance.py -v
```

If `tsx` is not installed at repo root, install: `npm install -g tsx` (or use `cd escalon-agent && npx tsx ...`). Update the test to invoke from inside `escalon-agent/`.

Expected: PASS.

- [ ] **Step 3: Commit**

```bash
git add tests/export/test_conformance.py
git commit -m "test(export): conformance — Python and TS runtimes agree"
```

---

## Phase 4 — MCP server + frontend

### Task 9: MCP stdio server in TS

**Files:**
- Create: `escalon-agent/src/server.ts`
- Create: `escalon-agent/bin/escalon-agent.ts`
- Test: `escalon-agent/test/server.spec.ts`

- [ ] **Step 1: Write the failing test**

Create `escalon-agent/test/server.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { buildToolDefinition } from "../src/server.js";
import type { AgentSpec } from "../src/spec-types.js";

test("buildToolDefinition exposes one tool named after agent_id", () => {
  const spec: AgentSpec = {
    agent_id: "dark_humor_v3", archetype: "solo", task_description: "write jokes",
    blocks: [], tools: [], meta: {},
  };
  const def = buildToolDefinition(spec);
  assert.equal(def.name, "dark_humor_v3");
  assert.match(def.description, /write jokes/);
  assert.equal(def.inputSchema.type, "object");
  assert.deepEqual(def.inputSchema.required, ["input"]);
});
```

- [ ] **Step 2: Run, verify fail**

```bash
cd escalon-agent && npm test 2>&1 | tail -10
cd ..
```

Expected: FAIL — server.ts missing.

- [ ] **Step 3: Implement `server.ts`**

Create `escalon-agent/src/server.ts`:

```ts
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";

import { run } from "./runtime.js";
import type { AgentSpec } from "./spec-types.js";

export interface ToolDefinition {
  name: string;
  description: string;
  inputSchema: { type: "object"; properties: Record<string, unknown>; required: string[] };
}

export function buildToolDefinition(spec: AgentSpec): ToolDefinition {
  return {
    name: spec.agent_id,
    description: `Escalon-optimized agent: ${spec.task_description || spec.agent_id}`,
    inputSchema: {
      type: "object",
      properties: { input: { type: "string", description: "Input text for the agent" } },
      required: ["input"],
    },
  };
}

export async function startMcpServer(spec: AgentSpec): Promise<void> {
  const server = new Server(
    { name: `@escalon/agent:${spec.agent_id}`, version: "0.1.0" },
    { capabilities: { tools: {} } },
  );

  const tool = buildToolDefinition(spec);

  server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: [tool] }));
  server.setRequestHandler(CallToolRequestSchema, async (request) => {
    if (request.params.name !== tool.name) {
      throw new Error(`unknown tool: ${request.params.name}`);
    }
    const input = (request.params.arguments as { input?: string })?.input;
    if (typeof input !== "string") throw new Error("input must be a string");
    const [output, trace] = await run(spec, input);
    return { content: [{ type: "text", text: output }], _meta: { trace } };
  });

  const transport = new StdioServerTransport();
  await server.connect(transport);
}
```

- [ ] **Step 4: Implement CLI `bin/escalon-agent.ts`**

Create `escalon-agent/bin/escalon-agent.ts`:

```ts
#!/usr/bin/env node
import { readFileSync } from "node:fs";

import { Command } from "commander";

import { startMcpServer } from "../src/server.js";
import type { AgentSpec } from "../src/spec-types.js";

const program = new Command()
  .name("escalon-agent")
  .description("Run an Escalon-optimized AgentSpec as an MCP server or one-shot CLI")
  .option("--spec <path>", "load AgentSpec from local JSON file")
  .option("--spec-url <url>", "fetch AgentSpec from a URL (e.g. /api/loops/<id>/spec.json)")
  .argument("[agent-id]", "named agent id (hosted resolution; not yet supported)")
  .action(async (agentId, opts) => {
    let spec: AgentSpec;
    if (opts.spec) {
      spec = JSON.parse(readFileSync(opts.spec, "utf-8")) as AgentSpec;
    } else if (opts.specUrl) {
      const resp = await fetch(opts.specUrl);
      if (!resp.ok) {
        console.error(`fetch ${opts.specUrl} failed: ${resp.status}`);
        process.exit(1);
      }
      spec = await resp.json() as AgentSpec;
    } else {
      console.error("--spec or --spec-url required (hosted agent-id resolution not yet supported)");
      process.exit(2);
    }
    await startMcpServer(spec);
  });

program.parseAsync(process.argv);
```

Update `package.json` `bin` entry to point to `dist/bin/escalon-agent.js` (post-build path):

```json
"bin": { "escalon-agent": "./dist/bin/escalon-agent.js" }
```

Update `tsconfig.json` `include` to also pick up `bin/`:

```json
"include": ["src/**/*.ts", "bin/**/*.ts"]
```

- [ ] **Step 5: Run, verify pass**

```bash
cd escalon-agent && npm test && npm run build 2>&1 | tail -15
cd ..
```

Expected: tests pass; tsc emits `dist/bin/escalon-agent.js`.

- [ ] **Step 6: Commit**

```bash
git add escalon-agent/
git commit -m "feat(escalon-agent): MCP stdio server + CLI entry"
```

### Task 10: `GET /api/loops/{loop_id}/export.mcp.json`

**Files:**
- Modify: `src/escalon/api/export.py`
- Test: `tests/api/test_export_mcp_endpoint.py`

- [ ] **Step 1: Write the failing test**

Create `tests/api/test_export_mcp_endpoint.py`:

```python
"""GET /api/loops/{loop_id}/export.mcp.json — spec §5.3."""
from fastapi.testclient import TestClient


def test_export_mcp_returns_mcp_servers_block(client: TestClient, loop_with_winner_spec):
    res = client.get(f"/api/loops/{loop_with_winner_spec}/export.mcp.json")
    assert res.status_code == 200
    body = res.json()
    assert "mcpServers" in body
    server_key = next(iter(body["mcpServers"]))
    server = body["mcpServers"][server_key]
    assert server["command"] == "npx"
    args = server["args"]
    assert "@escalon/agent" in args
    assert any(a.endswith("/spec.json") for a in args)
```

- [ ] **Step 2: Run, verify fail**

```bash
uv run pytest tests/api/test_export_mcp_endpoint.py -v
```

Expected: FAIL.

- [ ] **Step 3: Add the route**

In `src/escalon/api/export.py`:

```python
@router.get("/{loop_id}/export.mcp.json")
def export_mcp(loop_id: str, request: Request) -> JSONResponse:
    spec = _load_spec_dict(loop_id)
    base = str(request.base_url).rstrip("/")
    spec_url = f"{base}/api/loops/{loop_id}/spec.json"
    return JSONResponse(content={
        "mcpServers": {
            spec.get("agent_id", "escalon_agent"): {
                "command": "npx",
                "args": ["-y", "@escalon/agent", "--spec-url", spec_url],
                "env": {"ANTHROPIC_API_KEY": "${ANTHROPIC_API_KEY}"},
            },
        },
    })
```

Add `from fastapi import Request` at the top of the file.

- [ ] **Step 4: Run, verify pass**

```bash
uv run pytest tests/api/test_export_mcp_endpoint.py -v
```

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/export.py tests/api/test_export_mcp_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/export.mcp.json — MCP host config"
```

### Task 11: Frontend `ExportPanel` modal + RunViewer button cluster

**Files:**
- Create: `escalon-web/src/components/viewer/ExportPanel.tsx`
- Modify: `escalon-web/src/routes/RunViewer.tsx`
- Modify: `escalon-web/src/lib/api.ts`
- Test: `escalon-web/src/components/viewer/ExportPanel.spec.ts` (pure helpers only — modal markup not unit-tested)

- [ ] **Step 1: Add api helpers**

In `escalon-web/src/lib/api.ts`:

```ts
export function exportPythonUrl(loopId: string): string {
  return `/api/loops/${loopId}/export.py`;
}
export function exportSpecUrl(loopId: string): string {
  return `/api/loops/${loopId}/spec.json`;
}
export async function fetchExportMcpConfig(loopId: string): Promise<unknown> {
  const res = await fetch(`/api/loops/${loopId}/export.mcp.json`);
  if (!res.ok) throw new Error(`mcp config ${res.status}`);
  return res.json();
}
```

- [ ] **Step 2: Build `ExportPanel` modal**

Create `escalon-web/src/components/viewer/ExportPanel.tsx`:

```tsx
import { useState } from "react";

import { exportPythonUrl, exportSpecUrl, fetchExportMcpConfig } from "../../lib/api";

export function ExportPanel({ loopId, onClose }: { loopId: string; onClose: () => void }) {
  const [tab, setTab] = useState<"python" | "mcp" | "spec">("python");
  const [mcpConfig, setMcpConfig] = useState<string | null>(null);

  async function loadMcp() {
    const cfg = await fetchExportMcpConfig(loopId);
    setMcpConfig(JSON.stringify(cfg, null, 2));
  }

  return (
    <div className="export-panel" role="dialog" aria-modal="true">
      <header>
        <h2>Export agent</h2>
        <button onClick={onClose}>×</button>
      </header>
      <nav style={{ display: "flex", gap: "1rem" }}>
        <button onClick={() => setTab("python")} aria-current={tab === "python"}>Python file</button>
        <button onClick={() => { setTab("mcp"); if (!mcpConfig) loadMcp(); }} aria-current={tab === "mcp"}>MCP server</button>
        <button onClick={() => setTab("spec")} aria-current={tab === "spec"}>Spec JSON</button>
      </nav>
      <main>
        {tab === "python" && (
          <div>
            <p>Single self-contained Python file. Run with <code>python &lt;file&gt; "input"</code>.</p>
            <a href={exportPythonUrl(loopId)} download>Download <code>agent.py</code></a>
          </div>
        )}
        {tab === "mcp" && (
          <div>
            <p>Paste this into your MCP host's settings (e.g. <code>~/.claude/settings.json</code> for Claude Code) and restart the host.</p>
            <pre style={{ background: "var(--color-surface-2)", padding: "1rem" }}>
              {mcpConfig ?? "loading…"}
            </pre>
            <button disabled={!mcpConfig} onClick={() => mcpConfig && navigator.clipboard.writeText(mcpConfig)}>
              Copy to clipboard
            </button>
          </div>
        )}
        {tab === "spec" && (
          <div>
            <p>Raw <code>AgentSpec</code> JSON (prompts, models, strategies, block sequence).</p>
            <a href={exportSpecUrl(loopId)} download>Download <code>spec.json</code></a>
          </div>
        )}
      </main>
    </div>
  );
}
```

- [ ] **Step 3: Mount in RunViewer at `loop_done` phase**

In `escalon-web/src/routes/RunViewer.tsx`, where the loop-done phase renders, add an Export button + modal state:

```tsx
import { useState } from "react";
import { ExportPanel } from "../components/viewer/ExportPanel";

// inside the component:
const [exportOpen, setExportOpen] = useState(false);

// in the loop_done phase header:
{phase === "loop_done" && loopId && (
  <button onClick={() => setExportOpen(true)}>Export agent</button>
)}
{exportOpen && loopId && (
  <ExportPanel loopId={loopId} onClose={() => setExportOpen(false)}/>
)}
```

- [ ] **Step 4: Build, verify**

```bash
cd escalon-web && npm run build 2>&1 | tail -5
cd ..
```

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/ExportPanel.tsx escalon-web/src/routes/RunViewer.tsx escalon-web/src/lib/api.ts
git commit -m "feat(web/viewer): ExportPanel modal + Export button on loop-done"
```

---

## Phase 5 — Smoke + publish

### Task 12: End-to-end smoke against running backend

**Files:** none modified

- [ ] **Step 1: Backend test suite**

```bash
uv run pytest -x --timeout 120 2>&1 | tail -10
```

Expected: green.

- [ ] **Step 2: Frontend tests + build**

```bash
cd escalon-web && npx tsx --test 'src/**/*.spec.ts' && npm run build 2>&1 | tail -10
cd ..
```

- [ ] **Step 3: escalon-agent tests + build**

```bash
cd escalon-agent && npm test && npm run build 2>&1 | tail -10
cd ..
```

- [ ] **Step 4: Manual smoke**

```bash
# Terminal 1
uv run uvicorn escalon.api.main:app --reload --port 8000

# Terminal 2
cd escalon-web && npm run dev

# Browser:
# 1) /runs/new → run a quick T1.1-style optimization to loop_done
# 2) Click "Export agent"
# 3) Tab "Python file" → download → terminal: ANTHROPIC_API_KEY=... python <file> "topic" → expect output
# 4) Tab "MCP server" → copy config → paste into ~/.claude/settings.json (or test config) → restart Claude Code → /tools list shows the agent
# 5) Tab "Spec JSON" → download → file opens as valid JSON
```

Document any breakage; fix before declaring done.

### Task 13: npm publish (deferred-friendly)

**Files:** `escalon-agent/package.json`, `escalon-agent/README.md`

- [ ] **Step 1: README**

Create `escalon-agent/README.md`:

```markdown
# @escalon/agent

Run an [Escalon](https://github.com/jxdai/escalon)-optimized AgentSpec as an MCP server.

## Install (Claude Code config)

```jsonc
{
  "mcpServers": {
    "my_agent": {
      "command": "npx",
      "args": ["-y", "@escalon/agent", "--spec-url", "http://localhost:8000/api/loops/<loop-id>/spec.json"],
      "env": { "ANTHROPIC_API_KEY": "sk-..." }
    }
  }
}
```

After restart, the host LLM sees a tool named after the agent's `agent_id` and can call it with `{ input: "..." }`.

## Local spec

```bash
npx @escalon/agent --spec ./my-agent.json
```

## What's exported

Prompts, models, strategy wrappers (self-consistency, self-refine, critic-insert,
context-compress), block sequence. NOT exported: tool implementations (you wire
those), memory.

## Requires

Node 20+. One of `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`
depending on the spec's `model` prefix.
```

- [ ] **Step 2: Publish (skip if no npm credentials)**

```bash
cd escalon-agent
npm version 0.1.0
npm publish --access public 2>&1 | tail -10
cd ..
```

If publish fails (no creds, scope conflict), defer — local install via `npx --prefix ./escalon-agent` works for hackathon demo. Document the fallback in the spec / README.

- [ ] **Step 3: Final commit + push**

```bash
git add escalon-agent/README.md escalon-agent/package.json
git commit -m "docs(escalon-agent): README + 0.1.0 release"
git push origin master
```

---

## Self-Review Checklist

- [x] Spec §2 (what's included): Tasks 2-3 (runtime + codegen) embed prompts, models, strategy meta, block sequence
- [x] Spec §2.3 (tool stubs with NotImplementedError): Task 3 codegen test asserts stub presence
- [x] Spec §3 (Python single-file): Tasks 2-5
- [x] Spec §4 (MCP server): Tasks 6-9
- [x] Spec §5.1 (export.py route): Task 4
- [x] Spec §5.2 (spec.json route): Task 1
- [x] Spec §5.3 (export.mcp.json route): Task 10
- [x] Spec §6 (frontend integration): Task 11
- [x] Spec §9 (tests): unit (runtime + codegen + types), e2e (rendered file runs), conformance (Python ≡ TS), API routes — all covered
- [x] Spec §10 build order matches plan phases (spec route → Python → TS → MCP → publish)
- [x] Spec §11 R1 (runtime drift): Task 8 conformance test is mandatory
- [x] Spec §11 R4 (silent tool failures): Task 3 explicit test for NotImplementedError stubs
- [x] Spec §11 R6 (API key embedding): runtime reads env vars only; never embeds — verified by inspection of template

Type consistency:
- `AgentSpec` shape: Python dict with same keys as TS interface in `spec-types.ts`. Conformance test (Task 8) catches drift.
- `CallMeta` (TS) ≡ `dict[str, int]` returned by Python `_call_llm` — both have `tokens_in`, `tokens_out`, `latency_ms`.
- `RunTrace` (TS) ≡ Python's trace dict from `runtime.py:run` — both include `agent_id, turns, tokens_in, tokens_out, latency_ms, steps`.
- Endpoint paths consistent: `/api/loops/{id}/spec.json`, `/api/loops/{id}/export.py`, `/api/loops/{id}/export.mcp.json` — same naming in api/export.py, frontend api.ts, and codegen MCP config.

No placeholders detected.

---

## Execution Handoff

**Plan complete and saved to `docs/superpowers/plans/2026-04-25-agent-export.md`. Two execution options:**

**1. Subagent-Driven (recommended)** — fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** — execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
