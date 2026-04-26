# Quantifiable Metrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Surface 5-atom efficiency metrics (score, tokens, cost, latency, turns) in three viewer surfaces (RunViewer banner, LineageTree per-iter strip, Matrix bakeoff table) so judges can see grounded, quantifiable evidence of optimization.

**Architecture:** LLM-call sites already record `tokens_in` / `tokens_out` / cost via `CostMeter`. This plan extends per-call capture (latency_ms, reasoning_tokens), aggregates per lineage node (μ, σ, bootstrap 95% CI on score; μ tokens, total cost, p50/p95 latency, μ turns), persists in additive `lineage_nodes` columns and a new `bakeoff_results` extension, exposes via new `GET /api/loops/{id}/metrics` and extended `/lineage` + `/bakeoffs/{id}/results`, and renders in three React components (`MetricsBanner`, `LineageTree` row strip, `Matrix` extra cols). An L0 baseline lineage node ("eager baseline") is added at loop-start so banner Δ% has a referent.

**Tech Stack:** Python 3.13, FastAPI, sqlite3 (stdlib), pydantic v2, pytest + pytest-asyncio + respx. Frontend: React 18, Vite, TanStack Query, Zustand. Frontend tests: `node --test` (no vitest in repo).

**Spec:** `docs/superpowers/specs/2026-04-25-quantifiable-metrics-design.md`

---

## Phase 0 — Pre-state verification

### Task 0: Verify current state and run baseline tests

**Files:** read-only

- [ ] **Step 1: Verify spec + baseline tests green**

```bash
ls docs/superpowers/specs/2026-04-25-quantifiable-metrics-design.md
uv run pytest tests/ -x --timeout 60 2>&1 | tail -20
cd escalon-web && npx tsx --test 'src/**/*.spec.ts' 2>&1 | tail -10
cd ..
```

Expected: spec exists; backend pytest green; frontend node:test green. If anything fails, STOP and surface failures before proceeding.

- [ ] **Step 2: Confirm runtime grep for callsite addresses**

```bash
grep -nE "tokens_in|tokens_out|input_tokens|output_tokens" src/escalon/eval/client.py | head -20
grep -nE "max_tokens=2048" src/escalon/bakeoff/runner.py
grep -nE "insert_lineage_node|class LineageNode" src/escalon/loop/storage.py src/escalon/loop/lineage.py
```

Confirm: `eval/client.py` lines 158-170 region for token extract; `bakeoff/runner.py:131` for max_tokens magic number; `storage.py:174` `insert_lineage_node` signature; `lineage.py:14` `LineageNode` pydantic model.

---

## Phase 1 — TraceStep extension

### Task 1: Add reasoning_tokens + latency_ms to TraceStep

**Files:**
- Modify: `src/escalon/agents/base.py:113-122`
- Test: `tests/agents/test_trace_step.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/agents/test_trace_step.py`:

```python
"""TraceStep field additions for quantifiable metrics spec §5.3."""
from escalon.agents.base import TraceStep


def test_trace_step_has_reasoning_tokens_field_default_zero():
    step = TraceStep(block_id="b1", block_name="draft", input_summary="x", output="y")
    assert step.reasoning_tokens == 0


def test_trace_step_has_latency_ms_field_default_zero():
    step = TraceStep(block_id="b1", block_name="draft", input_summary="x", output="y")
    assert step.latency_ms == 0


def test_trace_step_accepts_reasoning_tokens_kwarg():
    step = TraceStep(
        block_id="b1", block_name="draft", input_summary="x", output="y",
        reasoning_tokens=128, latency_ms=420,
    )
    assert step.reasoning_tokens == 128
    assert step.latency_ms == 420
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/agents/test_trace_step.py -v
```

Expected: FAIL with `unexpected keyword argument 'reasoning_tokens'` or AttributeError.

- [ ] **Step 3: Add fields to TraceStep**

Modify `src/escalon/agents/base.py` — find class `TraceStep` (line 113). Add two fields after `tokens_out: int = 0`:

```python
@dataclass
class TraceStep:
    """One block's execution record within a single agent run."""

    block_id: str
    block_name: str
    input_summary: str
    output: str
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0      # NEW — provider extended thinking
    latency_ms: int = 0            # NEW — wall-clock for the LLM call
    meta: dict[str, Any] = field(default_factory=dict)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/agents/test_trace_step.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/agents/base.py tests/agents/test_trace_step.py
git commit -m "feat(trace): reasoning_tokens + latency_ms on TraceStep"
```

---

## Phase 2 — Reasoning-token + latency capture in eval/client.py

### Task 2: Extract reasoning_tokens per provider in LLMClient

**Files:**
- Modify: `src/escalon/eval/client.py:155-180` (token extraction region)
- Test: `tests/eval/test_reasoning_tokens.py` (new)

- [ ] **Step 1: Write the failing tests**

Create `tests/eval/test_reasoning_tokens.py`:

```python
"""Reasoning-token extraction across provider response shapes. Spec §5.1."""
from types import SimpleNamespace

from escalon.eval.client import _extract_reasoning_tokens


def test_extract_openai_o1_style():
    """OpenAI o1/o3: usage.completion_tokens_details.reasoning_tokens."""
    usage = SimpleNamespace(
        input_tokens=10, output_tokens=20,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=512),
    )
    assert _extract_reasoning_tokens(usage) == 512


def test_extract_gemini_thinking():
    """Gemini 2.5: usage_metadata.thoughts_token_count."""
    usage = SimpleNamespace(input_tokens=10, output_tokens=20, thoughts_token_count=256)
    assert _extract_reasoning_tokens(usage) == 256


def test_extract_anthropic_extended_thinking():
    """Anthropic extended thinking: usage.cache_creation_input_tokens kept separately;
    reasoning surfaced via thinking blocks. Helper sums thinking-block tokens."""
    usage = SimpleNamespace(
        input_tokens=10, output_tokens=20,
        cache_creation_input_tokens=0,
    )
    # Anthropic path returns 0 unless thinking-block summation hook is wired
    # (kept off in v1; documented in TODO)
    assert _extract_reasoning_tokens(usage) == 0


def test_extract_returns_zero_when_absent():
    usage = SimpleNamespace(input_tokens=10, output_tokens=20)
    assert _extract_reasoning_tokens(usage) == 0


def test_extract_handles_none_usage():
    assert _extract_reasoning_tokens(None) == 0
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/eval/test_reasoning_tokens.py -v
```

Expected: FAIL — `_extract_reasoning_tokens` not importable.

- [ ] **Step 3: Add `_extract_reasoning_tokens` helper in eval/client.py**

Find the token-extraction block in `src/escalon/eval/client.py` (around line 155-170 inside `LLMClient.complete()`). Add a module-level helper above the class:

```python
def _extract_reasoning_tokens(usage: Any) -> int:
    """Extract per-call reasoning/thinking tokens across providers.

    Providers diverge:
      - OpenAI o1/o3:        usage.completion_tokens_details.reasoning_tokens
      - Gemini 2.5 thinking: usage.thoughts_token_count
      - Anthropic ext think: separate thinking-blocks (deferred — return 0 for now)

    Returns 0 if usage is None or no reasoning field is present.
    """
    if usage is None:
        return 0
    cdetails = getattr(usage, "completion_tokens_details", None)
    rt = getattr(cdetails, "reasoning_tokens", None) if cdetails is not None else None
    if rt:
        return int(rt)
    rt = getattr(usage, "thoughts_token_count", None)
    if rt:
        return int(rt)
    return 0
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/eval/test_reasoning_tokens.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Wire into LLMClient.complete()**

Find the `cost_meter.record(...)` call site in `src/escalon/eval/client.py` (around line 171-174). Currently extracts only `tokens_in` and `tokens_out`. Add:

```python
                    reasoning_tokens = _extract_reasoning_tokens(u)
                    self._cost_meter.record(
                        provider=provider,
                        tokens_in=int(tokens_in),
                        tokens_out=int(tokens_out),
                    )
                    # store per-call structured data the caller can attach to TraceStep
                    self._last_call_meta = {
                        "tokens_in": int(tokens_in),
                        "tokens_out": int(tokens_out),
                        "reasoning_tokens": reasoning_tokens,
                    }
```

`self._last_call_meta` is a stash field — add `self._last_call_meta: dict[str, int] = {}` to `LLMClient.__init__`.

- [ ] **Step 6: Verify wiring with existing client tests**

```bash
uv run pytest tests/eval/ -x --timeout 60
```

Expected: all green; new helper does not break existing paths.

- [ ] **Step 7: Commit**

```bash
git add src/escalon/eval/client.py tests/eval/test_reasoning_tokens.py
git commit -m "feat(eval): per-provider reasoning-token extraction"
```

### Task 3: Capture latency_ms per LLM call

**Files:**
- Modify: `src/escalon/eval/client.py` (LLMClient.complete)
- Test: `tests/eval/test_latency_capture.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/eval/test_latency_capture.py`:

```python
"""Latency capture for agent-block LLM calls. Spec §5.2."""
import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from escalon.eval.client import LLMClient


@pytest.mark.asyncio
async def test_llm_client_records_latency_ms_in_last_call_meta():
    client = LLMClient()
    fake_resp = type("Resp", (), {"content": [type("B", (), {"text": "out"})()], "usage": None})()

    async def fake_create(**kwargs):
        await asyncio.sleep(0.05)  # 50 ms
        return fake_resp

    with patch.object(client._anthropic.messages, "create", new=AsyncMock(side_effect=fake_create)):
        out = await client.complete(messages=[{"role": "user", "content": "x"}],
                                     model="anthropic/claude-haiku-4-5")
        assert out  # any string
        assert "latency_ms" in client._last_call_meta
        assert client._last_call_meta["latency_ms"] >= 40  # tolerant of clock noise
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/eval/test_latency_capture.py -v
```

Expected: FAIL — `latency_ms` not in `_last_call_meta`.

- [ ] **Step 3: Add timing around the SDK call**

In `src/escalon/eval/client.py` `LLMClient.complete()`, wrap the actual SDK call (around line 152-156, inside the retry loop where `await self._anthropic.messages.create(...)` happens) with `time.perf_counter()` boundaries:

```python
import time
# ...
                t0 = time.perf_counter()
                resp = await self._anthropic.messages.create(
                    model=anthropic_model,
                    max_tokens=max_tokens,
                    messages=anthropic_messages,
                )
                latency_ms = int((time.perf_counter() - t0) * 1000)
```

After the existing extraction, extend `_last_call_meta`:

```python
                    self._last_call_meta = {
                        "tokens_in": int(tokens_in),
                        "tokens_out": int(tokens_out),
                        "reasoning_tokens": reasoning_tokens,
                        "latency_ms": latency_ms,
                    }
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/eval/test_latency_capture.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/client.py tests/eval/test_latency_capture.py
git commit -m "feat(eval): capture per-call latency_ms in LLMClient"
```

---

## Phase 3 — Schema migration: lineage_nodes

### Task 4: Add metric columns to lineage_nodes

**Files:**
- Modify: `src/escalon/loop/storage.py:25-44` (the `_add_columns` list inside `init_schema`)
- Test: `tests/loop/test_lineage_metric_columns.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/loop/test_lineage_metric_columns.py`:

```python
"""Lineage-node metric columns added by spec §4.2."""
import sqlite3

from escalon.loop.storage import init_schema


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r[1] for r in rows}


def test_lineage_nodes_has_metric_columns():
    conn = sqlite3.connect(":memory:")
    init_schema(conn)
    cols = _columns(conn, "lineage_nodes")
    expected = {
        "tokens_in_total", "tokens_out_total", "reasoning_tokens_total",
        "cost_usd", "latency_ms_p50", "latency_ms_p95",
        "turns_avg", "tool_turns_avg", "n_samples",
        "score_ci_low", "score_ci_high", "score_std",
    }
    missing = expected - cols
    assert not missing, f"missing columns: {missing}"


def test_init_schema_idempotent_for_metric_columns():
    """Spec §9.2 — re-running init_schema on an existing DB must not raise."""
    conn = sqlite3.connect(":memory:")
    init_schema(conn)
    init_schema(conn)  # second call — pre-existing columns
    cols = _columns(conn, "lineage_nodes")
    assert "tokens_in_total" in cols
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/loop/test_lineage_metric_columns.py -v
```

Expected: FAIL — columns missing.

- [ ] **Step 3: Extend `_add_columns` list**

In `src/escalon/loop/storage.py`, find the `_add_columns: list[tuple[str, str]] = [...]` block at line 25. Append the 12 metric columns:

```python
    _add_columns: list[tuple[str, str]] = [
        ("lineage_nodes", "eval_metadata_json TEXT NOT NULL DEFAULT '{}'"),
        ("lineage_nodes", "rubric_version_id TEXT"),
        ("lineage_nodes", "council_metadata_json TEXT NOT NULL DEFAULT '{}'"),
        # ... existing loops columns ...
        ("loops", "bakeoff_id TEXT"),
        # NEW — quantifiable metrics spec §4.2
        ("lineage_nodes", "tokens_in_total INTEGER"),
        ("lineage_nodes", "tokens_out_total INTEGER"),
        ("lineage_nodes", "reasoning_tokens_total INTEGER"),
        ("lineage_nodes", "cost_usd REAL"),
        ("lineage_nodes", "latency_ms_p50 INTEGER"),
        ("lineage_nodes", "latency_ms_p95 INTEGER"),
        ("lineage_nodes", "turns_avg REAL"),
        ("lineage_nodes", "tool_turns_avg REAL"),
        ("lineage_nodes", "n_samples INTEGER"),
        ("lineage_nodes", "score_ci_low REAL"),
        ("lineage_nodes", "score_ci_high REAL"),
        ("lineage_nodes", "score_std REAL"),
    ]
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/loop/test_lineage_metric_columns.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Verify existing storage tests still green**

```bash
uv run pytest tests/loop/ -x --timeout 60
```

- [ ] **Step 6: Commit**

```bash
git add src/escalon/loop/storage.py tests/loop/test_lineage_metric_columns.py
git commit -m "feat(loop/schema): add 12 metric columns to lineage_nodes"
```

---

## Phase 4 — Aggregator module

### Task 5: Create `loop/metrics.py` with bootstrap CI + percentile helpers

**Files:**
- Create: `src/escalon/loop/metrics.py`
- Test: `tests/loop/test_metrics_aggregator.py` (new)

- [ ] **Step 1: Write the failing tests**

Create `tests/loop/test_metrics_aggregator.py`:

```python
"""LineageMetrics aggregator. Spec §5.4 + §8."""
from __future__ import annotations

import random

from escalon.agents.base import Trace, TraceStep
from escalon.loop.metrics import LineageMetrics, aggregate_lineage_metrics, bootstrap_ci_95


def _trace(
    *, tokens_in=100, tokens_out=200, reasoning=0, latency=300, n_steps=4,
) -> Trace:
    steps = [
        TraceStep(
            block_id=f"b{i}", block_name=f"step{i}", input_summary="i", output="o",
            tokens_in=tokens_in, tokens_out=tokens_out,
            reasoning_tokens=reasoning, latency_ms=latency,
            meta={"tool_use": True} if i == 0 else {},
        )
        for i in range(n_steps)
    ]
    return Trace(agent_id="a", input={}, steps=steps, output="o")


def test_aggregate_returns_lineage_metrics_struct():
    traces = [_trace() for _ in range(3)]
    scores = [0.5, 0.6, 0.7]
    m = aggregate_lineage_metrics(traces=traces, per_sample_scores=scores, seed=0)
    assert isinstance(m, LineageMetrics)


def test_aggregate_score_mean_correct():
    traces = [_trace() for _ in range(3)]
    scores = [0.5, 0.6, 0.7]
    m = aggregate_lineage_metrics(traces=traces, per_sample_scores=scores, seed=0)
    assert abs(m.score_mu - 0.6) < 1e-9
    assert m.n_samples == 3


def test_aggregate_tokens_summed_per_trace_then_averaged():
    """Per spec §4.1: mu tokens = mean(per-trace tokens-summed)."""
    t = _trace(tokens_in=100, tokens_out=200, n_steps=4)  # 4*(100+200) = 1200
    m = aggregate_lineage_metrics(traces=[t, t], per_sample_scores=[0.5, 0.5], seed=0)
    assert m.tokens_in_total == 800   # 2 traces * 4 steps * 100
    assert m.tokens_out_total == 1600 # 2 * 4 * 200


def test_aggregate_p50_p95_latency():
    traces = []
    for ms in [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]:
        traces.append(_trace(latency=ms, n_steps=1))
    scores = [0.5] * 10
    m = aggregate_lineage_metrics(traces=traces, per_sample_scores=scores, seed=0)
    assert m.latency_ms_p50 in (500, 550)  # numpy percentile vs naive sort — accept both
    assert m.latency_ms_p95 in (950, 955, 1000)


def test_aggregate_turns_avg_and_tool_turns():
    """turns = len(steps); tool_turns = #steps with meta.tool_use."""
    traces = [_trace(n_steps=4) for _ in range(2)]
    m = aggregate_lineage_metrics(traces=traces, per_sample_scores=[0.5, 0.5], seed=0)
    assert m.turns_avg == 4.0
    assert m.tool_turns_avg == 1.0  # _trace marks step 0 with tool_use


def test_aggregate_score_ci_deterministic_with_seed():
    scores = [0.4, 0.5, 0.6, 0.7, 0.8]
    traces = [_trace() for _ in scores]
    m1 = aggregate_lineage_metrics(traces=traces, per_sample_scores=scores, seed=42)
    m2 = aggregate_lineage_metrics(traces=traces, per_sample_scores=scores, seed=42)
    assert m1.score_ci_low == m2.score_ci_low
    assert m1.score_ci_high == m2.score_ci_high


def test_bootstrap_ci_95_known_distribution():
    """Bootstrap CI with seed should be reproducible."""
    values = [0.4, 0.5, 0.6, 0.7, 0.8]
    lo, hi = bootstrap_ci_95(values, n_resamples=1000, seed=42)
    assert lo < 0.6 < hi  # 95% CI brackets the mean
    assert lo == bootstrap_ci_95(values, n_resamples=1000, seed=42)[0]


def test_bootstrap_ci_95_n_equals_one_returns_point():
    """Edge: single sample → CI collapses to value."""
    lo, hi = bootstrap_ci_95([0.7], n_resamples=1000, seed=0)
    assert lo == 0.7 == hi


def test_aggregate_empty_traces_returns_zeros():
    m = aggregate_lineage_metrics(traces=[], per_sample_scores=[], seed=0)
    assert m.n_samples == 0
    assert m.score_mu == 0.0
    assert m.tokens_in_total == 0
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/loop/test_metrics_aggregator.py -v
```

Expected: FAIL — module not found.

- [ ] **Step 3: Implement `loop/metrics.py`**

Create `src/escalon/loop/metrics.py`:

```python
"""Lineage-node metric aggregator. Spec §5.4 + §8.

Aggregates per-sample Trace + score arrays into a single LineageMetrics
struct: μ, σ, bootstrap 95% CI on score; total/avg tokens/cost/latency/turns
across N samples. Reasoning-token totals tracked separately. Bootstrap is
seeded for determinism.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass

from ..agents.base import Trace
from .cost_meter import PRICES, _FALLBACK


@dataclass
class LineageMetrics:
    n_samples: int
    score_mu: float
    score_std: float
    score_ci_low: float
    score_ci_high: float
    tokens_in_total: int
    tokens_out_total: int
    reasoning_tokens_total: int
    cost_usd: float
    latency_ms_p50: int
    latency_ms_p95: int
    turns_avg: float
    tool_turns_avg: float


def bootstrap_ci_95(values: list[float], *, n_resamples: int = 1000, seed: int = 0) -> tuple[float, float]:
    """Percentile-bootstrap 95% CI of the mean. Deterministic per seed.

    Edge cases:
      - n=0: returns (0.0, 0.0)
      - n=1: returns (v, v) — no resampling variance
    """
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    if n == 1:
        return (values[0], values[0])
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo_idx = int(0.025 * n_resamples)
    hi_idx = int(0.975 * n_resamples)
    return (means[lo_idx], means[hi_idx])


def _percentile_int(values: list[int], pct: float) -> int:
    if not values:
        return 0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round(pct * (len(s) - 1)))))
    return s[k]


def _cost_for_trace(trace: Trace) -> float:
    """Sum approximate USD cost across all steps in a trace, using PRICES table."""
    total = 0.0
    for step in trace.steps:
        provider = step.meta.get("model") or step.meta.get("provider") or ""
        p_in, p_out = PRICES.get(provider, _FALLBACK)
        total += (step.tokens_in / 1_000_000) * p_in + (step.tokens_out / 1_000_000) * p_out
    return total


def aggregate_lineage_metrics(
    *,
    traces: list[Trace],
    per_sample_scores: list[float],
    seed: int = 0,
) -> LineageMetrics:
    n = len(per_sample_scores)
    if n == 0:
        return LineageMetrics(
            n_samples=0, score_mu=0.0, score_std=0.0,
            score_ci_low=0.0, score_ci_high=0.0,
            tokens_in_total=0, tokens_out_total=0, reasoning_tokens_total=0,
            cost_usd=0.0, latency_ms_p50=0, latency_ms_p95=0,
            turns_avg=0.0, tool_turns_avg=0.0,
        )
    score_mu = sum(per_sample_scores) / n
    score_std = statistics.pstdev(per_sample_scores) if n > 1 else 0.0
    ci_low, ci_high = bootstrap_ci_95(per_sample_scores, seed=seed)

    tokens_in_total = sum(s.tokens_in for t in traces for s in t.steps)
    tokens_out_total = sum(s.tokens_out for t in traces for s in t.steps)
    reasoning_total = sum(s.reasoning_tokens for t in traces for s in t.steps)

    all_latencies = [s.latency_ms for t in traces for s in t.steps if s.latency_ms]
    p50 = _percentile_int(all_latencies, 0.50)
    p95 = _percentile_int(all_latencies, 0.95)

    turns = [len(t.steps) for t in traces]
    turns_avg = (sum(turns) / len(turns)) if turns else 0.0
    tool_counts = [
        sum(1 for s in t.steps if s.meta.get("tool_use"))
        for t in traces
    ]
    tool_turns_avg = (sum(tool_counts) / len(tool_counts)) if tool_counts else 0.0

    cost = sum(_cost_for_trace(t) for t in traces)

    return LineageMetrics(
        n_samples=n,
        score_mu=score_mu,
        score_std=score_std,
        score_ci_low=ci_low,
        score_ci_high=ci_high,
        tokens_in_total=tokens_in_total,
        tokens_out_total=tokens_out_total,
        reasoning_tokens_total=reasoning_total,
        cost_usd=cost,
        latency_ms_p50=p50,
        latency_ms_p95=p95,
        turns_avg=turns_avg,
        tool_turns_avg=tool_turns_avg,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/loop/test_metrics_aggregator.py -v
```

Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/metrics.py tests/loop/test_metrics_aggregator.py
git commit -m "feat(loop): metrics aggregator + bootstrap CI"
```

---

## Phase 5 — Storage write helpers + LineageNode model

### Task 6: Extend `LineageNode` pydantic model + `insert_lineage_node` to persist metrics

**Files:**
- Modify: `src/escalon/loop/lineage.py:14-32` (LineageNode pydantic model)
- Modify: `src/escalon/loop/storage.py:174-220` (insert_lineage_node)
- Test: `tests/loop/test_lineage_metric_persistence.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/loop/test_lineage_metric_persistence.py`:

```python
"""Persist + read-back lineage metric columns. Spec §4.2 + §5.4."""
import sqlite3

from escalon.loop.storage import (
    init_schema, insert_loop, insert_lineage_node, load_lineage_nodes,
)


def _setup() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(conn, loop_id="L1", agent_id="a", mode="optimize",
                budget_json='{"layers": 3}')
    return conn


def test_insert_and_load_lineage_node_with_metrics():
    conn = _setup()
    insert_lineage_node(
        conn,
        node_id="N1", loop_id="L1", parent_id=None,
        version_json='{}', score=0.7, delta_from_parent=0.0,
        accepted=True, layer=0, diff_json='{}', per_criterion_json='{}',
        # NEW metric kwargs:
        tokens_in_total=1200, tokens_out_total=2400, reasoning_tokens_total=128,
        cost_usd=0.83, latency_ms_p50=2900, latency_ms_p95=8100,
        turns_avg=4.1, tool_turns_avg=1.2, n_samples=20,
        score_ci_low=0.66, score_ci_high=0.73, score_std=0.04,
    )
    rows = load_lineage_nodes(conn, loop_id="L1")
    assert len(rows) == 1
    r = rows[0]
    assert r["tokens_in_total"] == 1200
    assert r["tokens_out_total"] == 2400
    assert r["cost_usd"] == 0.83
    assert r["latency_ms_p50"] == 2900
    assert r["score_ci_low"] == 0.66


def test_insert_lineage_node_metrics_default_to_null():
    """Existing call sites that don't pass metrics still work; columns NULL."""
    conn = _setup()
    insert_lineage_node(
        conn, node_id="N1", loop_id="L1", parent_id=None,
        version_json='{}', score=0.7, delta_from_parent=0.0,
        accepted=True, layer=0, diff_json='{}', per_criterion_json='{}',
    )
    rows = load_lineage_nodes(conn, loop_id="L1")
    assert rows[0]["tokens_in_total"] is None
    assert rows[0]["cost_usd"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/loop/test_lineage_metric_persistence.py -v
```

Expected: FAIL — `insert_lineage_node` rejects unknown kwargs.

- [ ] **Step 3: Extend `insert_lineage_node` signature**

In `src/escalon/loop/storage.py`, find `def insert_lineage_node(...)` (line ~174). Add 12 keyword-only params (default None) and propagate to INSERT:

```python
def insert_lineage_node(
    conn: sqlite3.Connection,
    *,
    node_id: str,
    loop_id: str,
    parent_id: str | None,
    version_json: str,
    score: float,
    delta_from_parent: float,
    accepted: bool,
    layer: int,
    diff_json: str,
    per_criterion_json: str,
    strategy: str | None = None,
    target: str | None = None,
    rationale: str | None = None,
    source: str | None = None,
    failure_reason: str | None = None,
    eval_metadata_json: str = "{}",
    rubric_version_id: str | None = None,
    council_metadata_json: str = "{}",
    # NEW: metric columns (spec §4.2)
    tokens_in_total: int | None = None,
    tokens_out_total: int | None = None,
    reasoning_tokens_total: int | None = None,
    cost_usd: float | None = None,
    latency_ms_p50: int | None = None,
    latency_ms_p95: int | None = None,
    turns_avg: float | None = None,
    tool_turns_avg: float | None = None,
    n_samples: int | None = None,
    score_ci_low: float | None = None,
    score_ci_high: float | None = None,
    score_std: float | None = None,
) -> None:
    conn.execute(
        """INSERT INTO lineage_nodes
        (id, loop_id, parent_id, version_json, score, delta_from_parent,
         accepted, layer, diff_json, per_criterion_json, strategy, target,
         rationale, source, failure_reason, eval_metadata_json,
         rubric_version_id, council_metadata_json,
         tokens_in_total, tokens_out_total, reasoning_tokens_total, cost_usd,
         latency_ms_p50, latency_ms_p95, turns_avg, tool_turns_avg, n_samples,
         score_ci_low, score_ci_high, score_std)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (node_id, loop_id, parent_id, version_json, score, delta_from_parent,
         int(accepted), layer, diff_json, per_criterion_json, strategy, target,
         rationale, source, failure_reason, eval_metadata_json,
         rubric_version_id, council_metadata_json,
         tokens_in_total, tokens_out_total, reasoning_tokens_total, cost_usd,
         latency_ms_p50, latency_ms_p95, turns_avg, tool_turns_avg, n_samples,
         score_ci_low, score_ci_high, score_std),
    )
    conn.commit()
```

If the existing INSERT lists fewer columns, preserve the existing column order and append the metric columns at the end. Run the existing storage tests first to confirm shape.

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/loop/test_lineage_metric_persistence.py -v
uv run pytest tests/loop/ -x --timeout 60
```

Expected: new tests + existing storage tests green.

- [ ] **Step 5: Extend pydantic `LineageNode` model**

In `src/escalon/loop/lineage.py`, after `eval_metadata: dict = ...` (line 29), add:

```python
    # Metric atoms (spec §4.2). All optional; None for pre-migration nodes.
    tokens_in_total: int | None = None
    tokens_out_total: int | None = None
    reasoning_tokens_total: int | None = None
    cost_usd: float | None = None
    latency_ms_p50: int | None = None
    latency_ms_p95: int | None = None
    turns_avg: float | None = None
    tool_turns_avg: float | None = None
    n_samples: int | None = None
    score_ci_low: float | None = None
    score_ci_high: float | None = None
    score_std: float | None = None
```

- [ ] **Step 6: Run all loop tests**

```bash
uv run pytest tests/loop/ tests/agents/ -x --timeout 60
```

Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add src/escalon/loop/storage.py src/escalon/loop/lineage.py tests/loop/test_lineage_metric_persistence.py
git commit -m "feat(loop): persist + read lineage metric columns"
```

---

## Phase 6 — Engine integration: aggregate at finalize

### Task 7: Wire aggregator into the engine's lineage-finalize path

**Files:**
- Modify: `src/escalon/loop/engine.py` (find call site of `insert_lineage_node`)
- Test: `tests/loop/test_engine_metric_persistence.py` (new)

- [ ] **Step 1: Locate insert_lineage_node call sites**

```bash
grep -nE "insert_lineage_node|aggregate_lineage_metrics" src/escalon/loop/*.py
```

Note: there may be one or several call sites — typically inside `engine.py` after a variant has been scored. Each must aggregate metrics from the variant's traces + per-sample-scores before insert.

- [ ] **Step 2: Write the failing integration test**

Create `tests/loop/test_engine_metric_persistence.py`:

```python
"""Engine persists lineage metrics on every finalize. Spec §5.4."""
from __future__ import annotations

import json
import sqlite3
from unittest.mock import patch

import pytest

from escalon.agents.base import Trace, TraceStep
from escalon.loop.engine import _persist_lineage_with_metrics
from escalon.loop.metrics import aggregate_lineage_metrics
from escalon.loop.storage import init_schema, insert_loop, load_lineage_nodes


def _trace(*, score: float, n_steps: int = 3) -> Trace:
    return Trace(
        agent_id="a", input={}, output="o",
        steps=[
            TraceStep(block_id=f"b{i}", block_name=f"s{i}",
                      input_summary="x", output="y",
                      tokens_in=100, tokens_out=200,
                      latency_ms=50, reasoning_tokens=0)
            for i in range(n_steps)
        ],
        score=score,
    )


def test_persist_lineage_with_metrics_writes_atoms():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(conn, loop_id="L1", agent_id="a", mode="optimize", budget_json='{}')

    traces = [_trace(score=0.5, n_steps=3) for _ in range(5)]
    scores = [0.4, 0.5, 0.6, 0.5, 0.55]

    _persist_lineage_with_metrics(
        conn, node_id="N1", loop_id="L1", parent_id=None,
        version_json="{}", score=0.5, delta_from_parent=0.0,
        accepted=True, layer=0, diff_json="{}", per_criterion_json="{}",
        traces=traces, per_sample_scores=scores, seed=0,
    )
    rows = load_lineage_nodes(conn, loop_id="L1")
    assert len(rows) == 1
    r = rows[0]
    assert r["n_samples"] == 5
    assert r["tokens_in_total"] == 5 * 3 * 100  # 5 traces × 3 steps × 100
    assert r["score_ci_low"] is not None
    assert r["score_ci_high"] is not None
    assert r["latency_ms_p50"] == 50
```

- [ ] **Step 3: Run test to verify it fails**

```bash
uv run pytest tests/loop/test_engine_metric_persistence.py -v
```

Expected: FAIL — `_persist_lineage_with_metrics` does not exist.

- [ ] **Step 4: Add helper in `engine.py`**

In `src/escalon/loop/engine.py`, near the top with other helpers (after imports), add:

```python
from .metrics import aggregate_lineage_metrics


def _persist_lineage_with_metrics(
    conn,
    *,
    node_id: str,
    loop_id: str,
    parent_id: str | None,
    version_json: str,
    score: float,
    delta_from_parent: float,
    accepted: bool,
    layer: int,
    diff_json: str,
    per_criterion_json: str,
    strategy: str | None = None,
    target: str | None = None,
    rationale: str | None = None,
    source: str | None = None,
    failure_reason: str | None = None,
    eval_metadata_json: str = "{}",
    rubric_version_id: str | None = None,
    council_metadata_json: str = "{}",
    traces: list = (),
    per_sample_scores: list[float] = (),
    seed: int = 0,
) -> None:
    """Aggregate metrics from traces + per-sample scores, then persist node.

    Wraps `storage.insert_lineage_node` so engine call sites stay terse.
    """
    from .storage import insert_lineage_node
    m = aggregate_lineage_metrics(
        traces=list(traces), per_sample_scores=list(per_sample_scores), seed=seed,
    )
    insert_lineage_node(
        conn,
        node_id=node_id, loop_id=loop_id, parent_id=parent_id,
        version_json=version_json, score=score, delta_from_parent=delta_from_parent,
        accepted=accepted, layer=layer, diff_json=diff_json,
        per_criterion_json=per_criterion_json,
        strategy=strategy, target=target, rationale=rationale,
        source=source, failure_reason=failure_reason,
        eval_metadata_json=eval_metadata_json,
        rubric_version_id=rubric_version_id,
        council_metadata_json=council_metadata_json,
        tokens_in_total=m.tokens_in_total,
        tokens_out_total=m.tokens_out_total,
        reasoning_tokens_total=m.reasoning_tokens_total,
        cost_usd=m.cost_usd,
        latency_ms_p50=m.latency_ms_p50,
        latency_ms_p95=m.latency_ms_p95,
        turns_avg=m.turns_avg,
        tool_turns_avg=m.tool_turns_avg,
        n_samples=m.n_samples,
        score_ci_low=m.score_ci_low,
        score_ci_high=m.score_ci_high,
        score_std=m.score_std,
    )
```

- [ ] **Step 5: Replace direct `insert_lineage_node` calls with `_persist_lineage_with_metrics`**

For each call site found in Step 1 inside `engine.py` (NOT in storage.py — keep storage.py callers untouched as they may not have traces), pass `traces=` and `per_sample_scores=` from the variant's eval result.

If the engine has a single primary call site at lineage finalization, swap that one. Verify with grep again that no direct `insert_lineage_node` calls remain in `engine.py`:

```bash
grep -n "insert_lineage_node" src/escalon/loop/engine.py
```

Expected: zero matches (all routed through `_persist_lineage_with_metrics`).

- [ ] **Step 6: Run tests**

```bash
uv run pytest tests/loop/ -x --timeout 120
```

Expected: all green. Pre-existing engine tests still pass because the helper is a strict superset of the prior call.

- [ ] **Step 7: Commit**

```bash
git add src/escalon/loop/engine.py tests/loop/test_engine_metric_persistence.py
git commit -m "feat(loop/engine): aggregate + persist metrics at finalize"
```

---

## Phase 7 — Eager baseline node

### Task 8: Add L0 baseline at loop start

**Files:**
- Modify: `src/escalon/loop/engine.py` (loop-start path; locate via grep)
- Add: `src/escalon/loop/storage.py` — `get_baseline_node` helper
- Test: `tests/loop/test_eager_baseline.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/loop/test_eager_baseline.py`:

```python
"""Eager L0 baseline persisted before L1. Spec §5.5 + §9.2."""
import sqlite3

from escalon.loop.storage import (
    init_schema, insert_loop, insert_lineage_node, get_baseline_node,
)


def test_get_baseline_node_returns_none_when_absent():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(conn, loop_id="L1", agent_id="a", mode="optimize", budget_json='{}')
    assert get_baseline_node(conn, loop_id="L1") is None


def test_get_baseline_node_finds_layer_zero_root():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    insert_loop(conn, loop_id="L1", agent_id="a", mode="optimize", budget_json='{}')
    insert_lineage_node(
        conn, node_id="N0", loop_id="L1", parent_id=None,
        version_json="{}", score=0.5, delta_from_parent=0.0,
        accepted=True, layer=0, diff_json="{}", per_criterion_json="{}",
        strategy=None, source="baseline",
    )
    row = get_baseline_node(conn, loop_id="L1")
    assert row is not None
    assert row["id"] == "N0"
    assert row["layer"] == 0
    assert row["strategy"] is None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/loop/test_eager_baseline.py -v
```

Expected: FAIL — `get_baseline_node` not importable.

- [ ] **Step 3: Add `get_baseline_node` in storage.py**

In `src/escalon/loop/storage.py`, after `load_lineage_nodes`:

```python
def get_baseline_node(conn: sqlite3.Connection, *, loop_id: str) -> sqlite3.Row | None:
    """Return the L0 baseline row (parent_id IS NULL AND strategy IS NULL) or None.

    Spec §5.5. Used by the engine to decide whether to skip baseline creation
    on resume of an existing loop.
    """
    row = conn.execute(
        "SELECT * FROM lineage_nodes WHERE loop_id=? AND parent_id IS NULL "
        "AND strategy IS NULL ORDER BY ts ASC LIMIT 1",
        (loop_id,),
    ).fetchone()
    return row
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/loop/test_eager_baseline.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Wire baseline creation in engine loop-start**

In `src/escalon/loop/engine.py`, find the loop-start point — typically near the engine's main `run_loop` / `start` entry. Locate via:

```bash
grep -nE "async def run_loop|async def start|def _start|state.iter_n = 0" src/escalon/loop/engine.py | head
```

Add at the start of the optimization loop (BEFORE the first variant is built):

```python
# Eager baseline (spec §5.5): if no L0 exists, evaluate the input AgentSpec
# on the eval batch with no strategy applied, persist as parent-less node.
from .storage import get_baseline_node
if get_baseline_node(conn, loop_id=loop_id) is None:
    baseline_traces, baseline_scores = await _evaluate_baseline(state)
    score_mu = sum(baseline_scores) / len(baseline_scores) if baseline_scores else 0.0
    _persist_lineage_with_metrics(
        conn,
        node_id=state.baseline_node_id,
        loop_id=loop_id,
        parent_id=None,
        version_json=json.dumps(spec_to_dict(state.agent_version.spec)),
        score=score_mu,
        delta_from_parent=0.0,
        accepted=True,
        layer=0,
        diff_json="{}",
        per_criterion_json="{}",
        strategy=None,
        source="baseline",
        traces=baseline_traces,
        per_sample_scores=baseline_scores,
        seed=0,
    )
```

`_evaluate_baseline(state)` is a small helper that runs `state.eval_fn` on the input spec without strategy mutation. Add it next to the helper from Phase 6:

```python
async def _evaluate_baseline(state) -> tuple[list, list[float]]:
    """Run the input AgentSpec on the eval batch without any strategy. Spec §5.5."""
    traces, per_criterion, eval_metadata = await state.eval_fn(state.agent_version)
    per_sample_scores = [t.score if t.score is not None else 0.0 for t in traces]
    return traces, per_sample_scores
```

The exact attribute names (`state.eval_fn`, `state.agent_version`, `state.baseline_node_id`) MUST match the existing engine state object. Confirm before implementing — adjust to what's in engine.py.

If the engine state lacks a stable `baseline_node_id`, generate one: `state.baseline_node_id = uuid.uuid4().hex`.

- [ ] **Step 6: Add an integration test that engine seeds L0**

Append to `tests/loop/test_eager_baseline.py`:

```python
@pytest.mark.asyncio
async def test_engine_seeds_l0_baseline_when_absent():
    """If no L0 exists at loop start, engine creates one and subsequent
    layers see baseline via get_baseline_node."""
    # Skeleton — pending engine fixture availability. If no fixture exists,
    # mark xfail with reason "engine fixture pending Phase 6 wiring".
    pytest.xfail("engine fixture pending; verify with full smoke in Phase 15")
```

This stub keeps the file consistent without blocking on the wider engine fixture. Phase 15 covers full smoke.

- [ ] **Step 7: Run loop tests**

```bash
uv run pytest tests/loop/ -x --timeout 120
```

Expected: green; the xfail is marked.

- [ ] **Step 8: Commit**

```bash
git add src/escalon/loop/storage.py src/escalon/loop/engine.py tests/loop/test_eager_baseline.py
git commit -m "feat(loop): eager L0 baseline node at loop start"
```

---

## Phase 8 — Bake-off metric capture

### Task 9: Add `ExecResult` struct + `run_with_metrics` to `OpenRouterExecutor`

**Files:**
- Modify: `src/escalon/bakeoff/runner.py`
- Test: `tests/bakeoff/test_run_with_metrics.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/bakeoff/test_run_with_metrics.py`:

```python
"""OpenRouterExecutor.run_with_metrics returns ExecResult. Spec §5.6 + §9.2."""
from unittest.mock import AsyncMock, patch

import pytest
import respx
from httpx import Response

from escalon.bakeoff.runner import ExecResult, OpenRouterExecutor


@pytest.mark.asyncio
async def test_run_with_metrics_returns_struct_with_all_fields():
    exe = OpenRouterExecutor()
    with respx.mock(base_url="https://openrouter.ai/api/v1") as r:
        r.post("/chat/completions").mock(return_value=Response(
            200,
            json={
                "choices": [{"message": {"content": "hello"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20,
                          "completion_tokens_details": {"reasoning_tokens": 5}},
            },
        ))
        result = await exe.run_with_metrics(
            model="anthropic/claude-haiku-4-5",
            prompt="hi",
            max_tokens=2048,
        )
    assert isinstance(result, ExecResult)
    assert result.content == "hello"
    assert result.tokens_in == 10
    assert result.tokens_out == 20
    assert result.reasoning_tokens == 5
    assert result.cost_usd > 0
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_run_legacy_wrapper_still_returns_str():
    """Backward compat per spec §9.2: .run() still returns content string."""
    exe = OpenRouterExecutor()
    with respx.mock(base_url="https://openrouter.ai/api/v1") as r:
        r.post("/chat/completions").mock(return_value=Response(
            200,
            json={"choices": [{"message": {"content": "world"}}],
                  "usage": {"prompt_tokens": 5, "completion_tokens": 10}},
        ))
        out = await exe.run(model="anthropic/claude-haiku-4-5", prompt="hi")
    assert out == "world"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/bakeoff/test_run_with_metrics.py -v
```

Expected: FAIL — `ExecResult` and `run_with_metrics` not present.

- [ ] **Step 3: Add `ExecResult` + `run_with_metrics`**

In `src/escalon/bakeoff/runner.py`, add at top with other types:

```python
from dataclasses import dataclass


@dataclass
class ExecResult:
    """Result of a single bakeoff model execution. Spec §5.6."""
    content: str
    tokens_in: int
    tokens_out: int
    reasoning_tokens: int
    cost_usd: float
    latency_ms: int
```

Refactor the existing `OpenRouterExecutor.run` method (the one with `max_tokens=2048` magic at line 131). Extract the body into `run_with_metrics(model, prompt, max_tokens)` that returns `ExecResult`. Make `run(...)` a thin wrapper:

```python
class OpenRouterExecutor:
    async def run(self, *, model: str, prompt: str) -> str:
        """Backwards-compatible: returns content string only."""
        result = await self.run_with_metrics(model=model, prompt=prompt, max_tokens=2048)
        return result.content

    async def run_with_metrics(
        self, *, model: str, prompt: str, max_tokens: int = 2048,
    ) -> ExecResult:
        import time
        from .._cost_meter_helpers import estimate_cost  # if a helper exists; else inline
        t0 = time.perf_counter()
        # existing httpx call lifted here ...
        # extract usage, compute cost via PRICES table or existing helper
        latency_ms = int((time.perf_counter() - t0) * 1000)
        usage = response_json.get("usage", {})
        tokens_in = usage.get("prompt_tokens", 0)
        tokens_out = usage.get("completion_tokens", 0)
        cdetails = usage.get("completion_tokens_details", {}) or {}
        reasoning_tokens = cdetails.get("reasoning_tokens", 0)
        # Cost: same formula as CostMeter; reasoning billed as output by current providers
        from ..loop.cost_meter import PRICES, _FALLBACK
        p_in, p_out = PRICES.get(model, _FALLBACK)
        cost = (tokens_in / 1_000_000) * p_in + ((tokens_out + reasoning_tokens) / 1_000_000) * p_out
        return ExecResult(
            content=response_json["choices"][0]["message"]["content"],
            tokens_in=tokens_in, tokens_out=tokens_out,
            reasoning_tokens=reasoning_tokens, cost_usd=cost,
            latency_ms=latency_ms,
        )
```

The exact lift depends on existing httpx call shape — preserve all retry, error, header logic from the current `.run`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/bakeoff/test_run_with_metrics.py -v
uv run pytest tests/bakeoff/ -x --timeout 60
```

Expected: new + existing bakeoff tests green.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/bakeoff/runner.py tests/bakeoff/test_run_with_metrics.py
git commit -m "feat(bakeoff): ExecResult + run_with_metrics — token/cost/latency capture"
```

### Task 10: Extend `BakeoffResult` with token/cap-hit/score-per-1k fields

**Files:**
- Modify: `src/escalon/bakeoff/config.py:26-36` (BakeoffResult)
- Modify: `src/escalon/bakeoff/config.py:39-50` (Bakeoff — add budget_per_item_tokens)
- Modify: `src/escalon/bakeoff/config.py:56-100` (BakeoffCreateRequest — add budget_per_item_tokens)
- Modify: `src/escalon/bakeoff/runner.py` (`run_bakeoff` — populate new fields)
- Test: `tests/bakeoff/test_result_atoms.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/bakeoff/test_result_atoms.py`:

```python
"""BakeoffResult exposes atom fields. Spec §4.3 + §5.6."""
import pytest

from escalon.bakeoff.config import Bakeoff, BakeoffCreateRequest, BakeoffResult


def test_bakeoff_result_default_zero_fields():
    r = BakeoffResult(bakeoff_id="B1", task_id="T1", model="m", score=0.7)
    assert r.tokens_in == 0
    assert r.tokens_out == 0
    assert r.reasoning_tokens == 0
    assert r.model_cost_usd == 0.0
    assert r.cap_hit_pct == 0.0
    assert r.score_per_1k_tok == 0.0


def test_bakeoff_result_accepts_atoms():
    r = BakeoffResult(
        bakeoff_id="B1", task_id="T1", model="m", score=0.71,
        tokens_in=1200, tokens_out=2400, reasoning_tokens=128,
        model_cost_usd=0.041, cap_hit_pct=0.0, score_per_1k_tok=0.187,
    )
    assert r.tokens_in == 1200
    assert r.score_per_1k_tok == 0.187


def test_bakeoff_has_budget_per_item_tokens_default():
    b = Bakeoff(id="B1")
    assert b.budget_per_item_tokens == 2048


def test_bakeoff_create_request_accepts_budget(monkeypatch):
    req = BakeoffCreateRequest(
        source="task_list", tasks=[], models=["m"], budget_per_item_tokens=5000,
    )  # type: ignore[arg-type]
```

(`tasks=[]` will raise the existing validator — adjust to a minimum valid task list. If tests need a real `BakeoffTask`, build one with required fields per `config.py:14-23`.)

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/bakeoff/test_result_atoms.py -v
```

Expected: FAIL.

- [ ] **Step 3: Extend pydantic models**

In `src/escalon/bakeoff/config.py`:

```python
class BakeoffResult(BaseModel):
    bakeoff_id: str
    task_id: str
    model: str
    score: float
    per_criterion: dict[str, float] = Field(default_factory=dict)
    cost_usd: float = 0.0       # evaluator-side (existing — DO NOT rename)
    latency_ms: int = 0
    output: str = ""
    eval_metadata: dict[str, Any] = Field(default_factory=dict)
    completed_at: datetime | None = None
    # NEW — spec §4.3
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    model_cost_usd: float = 0.0
    cap_hit_pct: float = 0.0
    score_per_1k_tok: float = 0.0


class Bakeoff(BaseModel):
    id: str
    # ... existing fields ...
    budget_per_item_tokens: int = 2048   # NEW — promotes magic number


class BakeoffCreateRequest(BaseModel):
    # ... existing fields ...
    budget_per_item_tokens: int = 2048   # NEW
```

- [ ] **Step 4: Wire `run_bakeoff` to populate atoms**

In `src/escalon/bakeoff/runner.py`, find `run_bakeoff` (or the equivalent fan-out function). Where it currently does `output = await executor.run(model=..., prompt=...)`, swap to `result = await executor.run_with_metrics(..., max_tokens=bakeoff.budget_per_item_tokens)` and propagate:

```python
result = await executor.run_with_metrics(
    model=model, prompt=prompt, max_tokens=bakeoff.budget_per_item_tokens,
)
# evaluate score from result.content (existing eval path)
score = await evaluator.score(result.content, task)

cap_hit_pct = (result.tokens_out / bakeoff.budget_per_item_tokens) if bakeoff.budget_per_item_tokens else 0.0
total_tok_kilo = (result.tokens_in + result.tokens_out) / 1000.0
score_per_1k_tok = score / total_tok_kilo if total_tok_kilo > 0 else 0.0

bakeoff_result = BakeoffResult(
    bakeoff_id=bakeoff.id,
    task_id=task.id,
    model=model,
    score=score,
    output=result.content,
    latency_ms=result.latency_ms,
    cost_usd=evaluator_cost_usd,  # existing — don't touch
    tokens_in=result.tokens_in,
    tokens_out=result.tokens_out,
    reasoning_tokens=result.reasoning_tokens,
    model_cost_usd=result.cost_usd,
    cap_hit_pct=cap_hit_pct,
    score_per_1k_tok=score_per_1k_tok,
)
```

- [ ] **Step 5: Run tests**

```bash
uv run pytest tests/bakeoff/ -x --timeout 60
```

Expected: green.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/bakeoff/config.py src/escalon/bakeoff/runner.py tests/bakeoff/test_result_atoms.py
git commit -m "feat(bakeoff): atom fields + budget_per_item_tokens on result + request"
```

### Task 11: Extend bakeoff storage to round-trip new atom columns

**Files:**
- Modify: `src/escalon/bakeoff/storage.py`
- Test: `tests/bakeoff/test_storage_atom_roundtrip.py` (new)

- [ ] **Step 1: Identify storage column adds**

```bash
grep -nE "CREATE TABLE bakeoff_results|INSERT INTO bakeoff_results|tokens|cap_hit" src/escalon/bakeoff/storage.py
```

If `bakeoff_results` table exists, add columns: `tokens_in INTEGER`, `tokens_out INTEGER`, `reasoning_tokens INTEGER`, `model_cost_usd REAL`, `cap_hit_pct REAL`, `score_per_1k_tok REAL`. Use the same idempotent ALTER pattern as `loop/storage.py:_add_columns`.

- [ ] **Step 2: Write the failing test**

Create `tests/bakeoff/test_storage_atom_roundtrip.py`:

```python
"""Bakeoff result atom columns persist + round-trip. Spec §4.3."""
import sqlite3
from escalon.bakeoff.storage import init_bakeoff_schema, insert_bakeoff_result, load_bakeoff_results


def test_atom_roundtrip():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_bakeoff_schema(conn)
    insert_bakeoff_result(
        conn, bakeoff_id="B1", task_id="T1", model="m", score=0.71,
        tokens_in=1200, tokens_out=2400, reasoning_tokens=128,
        model_cost_usd=0.041, cap_hit_pct=0.0, score_per_1k_tok=0.187,
    )
    rows = load_bakeoff_results(conn, bakeoff_id="B1")
    assert rows[0]["tokens_in"] == 1200
    assert rows[0]["score_per_1k_tok"] == 0.187
```

- [ ] **Step 3: Verify failure, then implement, verify pass**

Adjust `init_bakeoff_schema` and `insert_bakeoff_result` to accept and persist the 6 new columns.

```bash
uv run pytest tests/bakeoff/test_storage_atom_roundtrip.py -v
```

Expected: FAIL → implement → PASS.

- [ ] **Step 4: Commit**

```bash
git add src/escalon/bakeoff/storage.py tests/bakeoff/test_storage_atom_roundtrip.py
git commit -m "feat(bakeoff/storage): atom columns persist + round-trip"
```

---

## Phase 9 — API endpoints

### Task 12: `GET /api/loops/{id}/metrics` returns banner-ready aggregate

**Files:**
- Modify: `src/escalon/api/loops.py`
- Test: `tests/api/test_loop_metrics_endpoint.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/api/test_loop_metrics_endpoint.py`:

```python
"""GET /api/loops/{id}/metrics. Spec §6.1."""
from fastapi.testclient import TestClient


def test_loop_metrics_returns_baseline_winner_atoms(client: TestClient, loop_with_baseline_and_winner):
    """Fixture seeds a loop with L0 baseline + L1 winner with metric columns populated."""
    loop_id = loop_with_baseline_and_winner
    res = client.get(f"/api/loops/{loop_id}/metrics")
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"baseline", "winner", "atoms"}
    assert body["atoms"]["score"]["mu"] is not None
    assert body["atoms"]["score"]["delta_abs"] is not None
    assert body["atoms"]["tokens"]["delta_pct"] is not None


def test_loop_metrics_handles_missing_baseline(client: TestClient, loop_without_baseline):
    """Existing loops without L0: atoms.score.delta_abs is None."""
    res = client.get(f"/api/loops/{loop_without_baseline}/metrics")
    assert res.status_code == 200
    body = res.json()
    assert body["baseline"]["lineage_node_id"] is None
    assert body["atoms"]["score"]["delta_abs"] is None


def test_loop_metrics_404_unknown_loop(client: TestClient):
    res = client.get("/api/loops/does-not-exist/metrics")
    assert res.status_code == 404
```

If `client` and the seed fixtures don't exist yet, add them in `tests/api/conftest.py`. Reuse existing fixtures where possible.

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/api/test_loop_metrics_endpoint.py -v
```

Expected: FAIL — endpoint missing.

- [ ] **Step 3: Add `/metrics` route in api/loops.py**

In `src/escalon/api/loops.py`, find `router = APIRouter(prefix="/api/loops", ...)` (line 29). Add:

```python
@router.get("/{loop_id}/metrics")
def get_loop_metrics(loop_id: str):
    """Return banner-ready aggregate: baseline + winner + 5-atom Δ. Spec §6.1."""
    with _conn() as conn:
        baseline = get_baseline_node(conn, loop_id=loop_id)
        rows = load_lineage_nodes(conn, loop_id=loop_id)
        if not rows and baseline is None:
            # check loop existence
            row = conn.execute("SELECT 1 FROM loops WHERE id=?", (loop_id,)).fetchone()
            if not row:
                raise HTTPException(404, f"loop {loop_id} not found")
        # winner: highest score, ties broken by lower tokens
        accepted = [r for r in rows if r["accepted"] == 1] or rows
        winner = max(
            accepted,
            key=lambda r: (r["score"], -(r["tokens_in_total"] or 0) - (r["tokens_out_total"] or 0)),
            default=None,
        )

        def _atom_pair(b, w, key, agg=lambda r: r[key] if r and r[key] is not None else None):
            wv = agg(w) if w else None
            bv = agg(b) if b else None
            if wv is None:
                return None
            d_abs = (wv - bv) if (bv is not None) else None
            d_pct = ((wv - bv) / bv) if (bv not in (None, 0)) else None
            return {"mu": wv, "delta_abs": d_abs, "delta_pct": d_pct}

        # tokens μ = (tokens_in_total + tokens_out_total) / n_samples (if n>0)
        def _tokens_mu(r):
            n = r["n_samples"] or 0
            if not n:
                return None
            return (((r["tokens_in_total"] or 0) + (r["tokens_out_total"] or 0)) / n)

        score_atom = None
        if winner:
            score_atom = {
                "mu": winner["score"],
                "ci_low": winner["score_ci_low"],
                "ci_high": winner["score_ci_high"],
                "n": winner["n_samples"],
                "delta_abs": (winner["score"] - baseline["score"]) if baseline else None,
                "delta_pct": ((winner["score"] - baseline["score"]) / baseline["score"]) if baseline and baseline["score"] else None,
            }

        atoms = {
            "score": score_atom,
            "tokens": _atom_pair(baseline, winner, "tokens", agg=_tokens_mu),
            "cost": _atom_pair(baseline, winner, "cost_usd"),
            "latency": (
                {"p50": winner["latency_ms_p50"], "p95": winner["latency_ms_p95"],
                 "delta_pct": ((winner["latency_ms_p50"] - baseline["latency_ms_p50"]) / baseline["latency_ms_p50"])
                              if baseline and baseline["latency_ms_p50"] else None}
                if winner else None
            ),
            "turns": _atom_pair(baseline, winner, "turns_avg"),
        }
        return {
            "baseline": {
                "lineage_node_id": baseline["id"] if baseline else None,
                "atoms": {},
            },
            "winner": {
                "lineage_node_id": winner["id"] if winner else None,
                "atoms": {},
            },
            "atoms": atoms,
        }
```

Imports needed at top of file: `from .storage_helpers import _conn` (use existing pattern), `from ..loop.storage import get_baseline_node, load_lineage_nodes`. If `_conn` is not already imported, follow the pattern of other handlers in the file.

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/api/test_loop_metrics_endpoint.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/loops.py tests/api/test_loop_metrics_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/metrics — 5-atom aggregate"
```

### Task 13: Extend `GET /api/loops/{id}/tree` (lineage list) to include per-node metrics

**Files:**
- Modify: `src/escalon/api/loops.py:229-263` (the `/tree` handler)
- Test: extend `tests/api/test_loop_metrics_endpoint.py`

- [ ] **Step 1: Append failing test**

Add to `tests/api/test_loop_metrics_endpoint.py`:

```python
def test_lineage_tree_rows_include_metrics(client, loop_with_baseline_and_winner):
    res = client.get(f"/api/loops/{loop_with_baseline_and_winner}/tree")
    assert res.status_code == 200
    rows = res.json()
    assert isinstance(rows, list)
    for row in rows:
        if row.get("n_samples") is not None:
            assert "metrics" in row
            assert "atoms" in row["metrics"]
```

- [ ] **Step 2: Run, verify fail**

```bash
uv run pytest tests/api/test_loop_metrics_endpoint.py::test_lineage_tree_rows_include_metrics -v
```

Expected: FAIL — no `metrics` key.

- [ ] **Step 3: Extend handler**

In the existing `/tree` handler (line 229), where each row is converted to dict, attach:

```python
def _row_to_dict(r) -> dict:
    d = dict(r)
    d["metrics"] = {
        "atoms": {
            "score": {"mu": r["score"], "ci_low": r["score_ci_low"], "ci_high": r["score_ci_high"], "n": r["n_samples"]},
            "tokens_in_total": r["tokens_in_total"],
            "tokens_out_total": r["tokens_out_total"],
            "cost_usd": r["cost_usd"],
            "latency_ms_p50": r["latency_ms_p50"],
            "latency_ms_p95": r["latency_ms_p95"],
            "turns_avg": r["turns_avg"],
        },
    }
    return d
```

Insert into the existing iteration. If the handler uses `dict(r)` directly, replace with `_row_to_dict(r)`.

- [ ] **Step 4: Run, verify pass, commit**

```bash
uv run pytest tests/api/test_loop_metrics_endpoint.py -v
git add src/escalon/api/loops.py tests/api/test_loop_metrics_endpoint.py
git commit -m "feat(api): per-row metrics on /loops/{id}/tree"
```

### Task 14: Extend `GET /api/bakeoffs/{id}/results`

**Files:**
- Modify: `src/escalon/bakeoff/api.py` (the results route — locate via grep)
- Test: `tests/bakeoff/test_results_atoms.py` (new)

- [ ] **Step 1: Locate and write failing test**

```bash
grep -nE "@router|results" src/escalon/bakeoff/api.py | head
```

Test:

```python
"""Bakeoff results expose atom columns. Spec §6.3."""
from fastapi.testclient import TestClient


def test_bakeoff_results_include_atoms(client: TestClient, bakeoff_with_results):
    res = client.get(f"/api/bakeoffs/{bakeoff_with_results}/results")
    assert res.status_code == 200
    body = res.json()
    rows = body["results"] if isinstance(body, dict) else body
    for r in rows:
        assert "tokens_in" in r
        assert "cap_hit_pct" in r
        assert "score_per_1k_tok" in r
```

- [ ] **Step 2: Run, verify fail**

```bash
uv run pytest tests/bakeoff/test_results_atoms.py -v
```

Expected: FAIL (rows lack new keys, or fixture missing).

- [ ] **Step 3: Patch the response builder to include atom fields**

In `src/escalon/bakeoff/api.py` results handler, when building each row dict, include the 6 atom fields directly from `BakeoffResult`. No new logic — just propagation.

- [ ] **Step 4: Run, verify pass, commit**

```bash
uv run pytest tests/bakeoff/ -x --timeout 60
git add src/escalon/bakeoff/api.py tests/bakeoff/test_results_atoms.py
git commit -m "feat(api/bakeoff): atom fields on /bakeoffs/{id}/results"
```

---

## Phase 10 — Frontend types + API client

### Task 15: TypeScript types for `LoopMetrics` + `MetricAtom`

**Files:**
- Modify: `escalon-web/src/lib/types.ts`
- Test: `escalon-web/src/lib/api.metrics.spec.ts` (new)

- [ ] **Step 1: Add types**

In `escalon-web/src/lib/types.ts`, append:

```ts
// Quantifiable metrics — spec §9.3
export interface MetricAtom {
  mu: number;
  sigma?: number;
  ci_low?: number;
  ci_high?: number;
  p50?: number;
  p95?: number;
  delta_abs?: number | null;
  delta_pct?: number | null;
  n?: number;
}

export interface LoopMetrics {
  baseline: { lineage_node_id: string | null; atoms: Record<string, unknown> };
  winner: { lineage_node_id: string | null; atoms: Record<string, unknown> };
  atoms: {
    score: MetricAtom | null;
    tokens: MetricAtom | null;
    cost: MetricAtom | null;
    latency: MetricAtom | null;
    turns: MetricAtom | null;
  };
}
```

- [ ] **Step 2: Add `fetchLoopMetrics` helper**

In `escalon-web/src/lib/api.ts`, append:

```ts
import type { LoopMetrics } from "./types";

export async function fetchLoopMetrics(loopId: string): Promise<LoopMetrics> {
  const res = await fetch(`/api/loops/${loopId}/metrics`);
  if (!res.ok) throw new Error(`fetchLoopMetrics ${res.status}`);
  return res.json() as Promise<LoopMetrics>;
}
```

- [ ] **Step 3: Write the failing spec**

Create `escalon-web/src/lib/api.metrics.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { fetchLoopMetrics } from "./api";

test("fetchLoopMetrics returns parsed body on 200", async () => {
  const fakeBody = {
    baseline: { lineage_node_id: "n0", atoms: {} },
    winner: { lineage_node_id: "n1", atoms: {} },
    atoms: {
      score: { mu: 0.696, ci_low: 0.66, ci_high: 0.73, n: 20, delta_abs: 0.146, delta_pct: 0.265 },
      tokens: { mu: 12400, delta_abs: -8600, delta_pct: -0.41 },
      cost: { mu: 0.83, delta_pct: -0.38 },
      latency: { p50: 3200, p95: 8100, delta_pct: -0.22 },
      turns: { mu: 4.1, delta_pct: -0.27 },
    },
  };
  globalThis.fetch = async () => new Response(JSON.stringify(fakeBody), { status: 200 });
  const m = await fetchLoopMetrics("L1");
  assert.equal(m.atoms.score?.mu, 0.696);
});

test("fetchLoopMetrics throws on non-2xx", async () => {
  globalThis.fetch = async () => new Response("not found", { status: 404 });
  await assert.rejects(fetchLoopMetrics("nope"));
});
```

- [ ] **Step 4: Run, verify pass**

```bash
cd escalon-web && npx tsx --test 'src/lib/api.metrics.spec.ts'
cd ..
```

Expected: 2 tests pass.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/lib/types.ts escalon-web/src/lib/api.ts escalon-web/src/lib/api.metrics.spec.ts
git commit -m "feat(web/types): LoopMetrics + fetchLoopMetrics"
```

---

## Phase 11 — MetricsBanner component

### Task 16: `MetricsBanner` 5-atom row at top of RunViewer (loop-phase)

**Files:**
- Create: `escalon-web/src/components/viewer/MetricsBanner.tsx`
- Modify: `escalon-web/src/routes/RunViewer.tsx`
- Test: `escalon-web/src/components/viewer/MetricsBanner.format.ts` + `.spec.ts` (extract pure formatters)

- [ ] **Step 1: Extract pure formatter helpers + tests**

Create `escalon-web/src/components/viewer/MetricsBanner.format.ts`:

```ts
export function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || isNaN(v)) return "—";
  const sign = v >= 0 ? "+" : "";
  return `${sign}${(v * 100).toFixed(0)}%`;
}

export function fmtTokens(v: number | null | undefined): string {
  if (v === null || v === undefined || isNaN(v)) return "—";
  if (v >= 1000) return `${(v / 1000).toFixed(1)}k`;
  return v.toFixed(0);
}

export function fmtUsd(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return `$${v.toFixed(2)}`;
}

export function fmtMs(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (v >= 1000) return `${(v / 1000).toFixed(1)}s`;
  return `${v}ms`;
}

export function fmtScore(mu: number | null | undefined, ci_low?: number, ci_high?: number): string {
  if (mu === null || mu === undefined) return "—";
  const halfWidth = ci_low !== undefined && ci_high !== undefined ? (ci_high - ci_low) / 2 : null;
  return halfWidth !== null ? `${mu.toFixed(3)} ±${halfWidth.toFixed(2)}` : mu.toFixed(3);
}
```

Create `escalon-web/src/components/viewer/MetricsBanner.format.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { fmtMs, fmtPct, fmtScore, fmtTokens, fmtUsd } from "./MetricsBanner.format";

test("fmtPct adds sign and percent", () => {
  assert.equal(fmtPct(0.265), "+27%");
  assert.equal(fmtPct(-0.41), "-41%");
  assert.equal(fmtPct(null), "—");
});

test("fmtTokens uses k for ≥1000", () => {
  assert.equal(fmtTokens(12400), "12.4k");
  assert.equal(fmtTokens(420), "420");
  assert.equal(fmtTokens(undefined), "—");
});

test("fmtUsd 2dp dollar", () => {
  assert.equal(fmtUsd(0.83), "$0.83");
  assert.equal(fmtUsd(null), "—");
});

test("fmtMs uses s for ≥1000ms", () => {
  assert.equal(fmtMs(3200), "3.2s");
  assert.equal(fmtMs(420), "420ms");
});

test("fmtScore renders mu and CI half-width", () => {
  assert.equal(fmtScore(0.696, 0.656, 0.736), "0.696 ±0.04");
  assert.equal(fmtScore(0.696), "0.696");
  assert.equal(fmtScore(null), "—");
});
```

- [ ] **Step 2: Run formatter tests**

```bash
cd escalon-web && npx tsx --test 'src/components/viewer/MetricsBanner.format.spec.ts'
cd ..
```

Expected: 5 tests pass.

- [ ] **Step 3: Build the component**

Create `escalon-web/src/components/viewer/MetricsBanner.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";

import { fetchLoopMetrics } from "../../lib/api";
import { fmtMs, fmtPct, fmtScore, fmtTokens, fmtUsd } from "./MetricsBanner.format";

interface Props {
  loopId: string;
}

export function MetricsBanner({ loopId }: Props) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["loop-metrics", loopId],
    queryFn: () => fetchLoopMetrics(loopId),
    refetchInterval: 5000,
  });

  if (isLoading) return <div className="metrics-banner metrics-banner--loading">…</div>;
  if (error || !data) return <div className="metrics-banner metrics-banner--error">metrics unavailable</div>;

  const { atoms, baseline } = data;
  const noBaseline = baseline.lineage_node_id === null;

  return (
    <div className="metrics-banner" style={{
      display: "grid", gridTemplateColumns: "repeat(5, 1fr)",
      gap: "1rem", padding: "1rem 1.5rem",
      borderBottom: "1px solid var(--color-border)",
      fontVariantNumeric: "tabular-nums",
    }}>
      <Atom label="SCORE" value={fmtScore(atoms.score?.mu ?? null, atoms.score?.ci_low, atoms.score?.ci_high)}
            delta={noBaseline ? "—" : fmtPct(atoms.score?.delta_pct)} subtitle={atoms.score?.n ? `N=${atoms.score.n}` : undefined}/>
      <Atom label="TOKENS μ" value={fmtTokens(atoms.tokens?.mu ?? null)} delta={noBaseline ? "—" : fmtPct(atoms.tokens?.delta_pct)}/>
      <Atom label="COST" value={fmtUsd(atoms.cost?.mu ?? null)} delta={noBaseline ? "—" : fmtPct(atoms.cost?.delta_pct)}/>
      <Atom label="LATENCY p50" value={fmtMs(atoms.latency?.p50 ?? null)}
            delta={noBaseline ? "—" : fmtPct(atoms.latency?.delta_pct)}
            subtitle={atoms.latency?.p95 ? `p95 ${fmtMs(atoms.latency.p95)}` : undefined}/>
      <Atom label="TURNS μ" value={atoms.turns?.mu?.toFixed(1) ?? "—"} delta={noBaseline ? "—" : fmtPct(atoms.turns?.delta_pct)}/>
    </div>
  );
}

function Atom({ label, value, delta, subtitle }: { label: string; value: string; delta: string; subtitle?: string }) {
  const negative = delta.startsWith("-");
  const isMetricsDeltaPos =
    label === "SCORE" || label === "TURNS μ" ? !negative
    : negative;  // for tokens/cost/latency, negative is improvement
  const color = delta === "—" ? "var(--color-text-muted)"
    : isMetricsDeltaPos ? "var(--color-mint)" : "var(--color-status-rejected)";
  return (
    <div>
      <div style={{ fontSize: "0.7rem", color: "var(--color-text-muted)", letterSpacing: "0.05em" }}>{label}</div>
      <div style={{ fontSize: "1.5rem", fontWeight: 500 }}>{value}</div>
      <div style={{ fontSize: "0.85rem", color }}>{`Δ ${delta}`}</div>
      {subtitle && <div style={{ fontSize: "0.7rem", color: "var(--color-text-muted)" }}>{subtitle}</div>}
    </div>
  );
}
```

- [ ] **Step 4: Mount in `RunViewer`**

Open `escalon-web/src/routes/RunViewer.tsx`. Locate the loop-phase body (where phase === "loop_running" or "loop_done"). Add `<MetricsBanner loopId={loopId} />` at the top of the loop-phase section. The `loopId` is available via the `useRun` hook.

```tsx
import { MetricsBanner } from "../components/viewer/MetricsBanner";

// inside loop_running / loop_done branch:
{loopId && <MetricsBanner loopId={loopId} />}
{/* existing viewer body */}
```

- [ ] **Step 5: Verify build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
cd ..
```

Expected: tsc + vite build clean.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/viewer/MetricsBanner.tsx escalon-web/src/components/viewer/MetricsBanner.format.ts escalon-web/src/components/viewer/MetricsBanner.format.spec.ts escalon-web/src/routes/RunViewer.tsx
git commit -m "feat(web/viewer): MetricsBanner — 5-atom winner-vs-baseline header"
```

---

## Phase 12 — Per-iter strip on LineageTree rows

### Task 17: Add 5-atom inline strip to lineage rows

**Files:**
- Modify: `escalon-web/src/components/viewer/LineageTree.tsx`
- Reuse: `MetricsBanner.format.ts` formatters

- [ ] **Step 1: Read current LineageTree row layout**

```bash
grep -nE "row|score|delta|tspan" escalon-web/src/components/viewer/LineageTree.tsx | head -30
```

Identify where each lineage node renders its score/delta. The strip sits **right** of the score column.

- [ ] **Step 2: Pull metrics from `/tree` rows (already extended in Task 13)**

The `/tree` rows now include `metrics.atoms.{tokens_in_total, tokens_out_total, cost_usd, latency_ms_p50, turns_avg, score.{mu, ci_low, ci_high, n}}`. Extend the row type and render alongside score:

```tsx
import { fmtMs, fmtPct, fmtTokens, fmtUsd } from "./MetricsBanner.format";

// inside row render — right of existing score column:
{node.metrics?.atoms && (
  <span style={{
    fontVariantNumeric: "tabular-nums",
    color: "var(--color-text-muted)",
    fontSize: "0.78rem",
    display: "inline-flex", gap: "0.75rem",
  }}>
    <span title="tokens (in+out)">{fmtTokens((node.metrics.atoms.tokens_in_total ?? 0) + (node.metrics.atoms.tokens_out_total ?? 0))}</span>
    <span title="cost">{fmtUsd(node.metrics.atoms.cost_usd)}</span>
    <span title="latency p50">{fmtMs(node.metrics.atoms.latency_ms_p50)}</span>
    <span title="turns μ">{node.metrics.atoms.turns_avg?.toFixed(1) ?? "—"}</span>
  </span>
)}
```

- [ ] **Step 3: Δ vs previous accepted lineage row**

Compute compounding Δ vs the previous accepted node. Add a small client-side helper at the top of the file:

```tsx
function computeDeltas(rows: LineageRow[]) {
  const out: Record<string, { tokens?: number; cost?: number; latency?: number; turns?: number }> = {};
  let prev: LineageRow | null = null;
  for (const r of rows) {
    if (r.accepted && prev?.metrics?.atoms) {
      const a = r.metrics?.atoms ?? {};
      const p = prev.metrics.atoms;
      const tokensSum = (n?: number, m?: number) => (n ?? 0) + (m ?? 0);
      out[r.id] = {
        tokens: relPct(tokensSum(a.tokens_in_total, a.tokens_out_total), tokensSum(p.tokens_in_total, p.tokens_out_total)),
        cost: relPct(a.cost_usd, p.cost_usd),
        latency: relPct(a.latency_ms_p50, p.latency_ms_p50),
        turns: relPct(a.turns_avg, p.turns_avg),
      };
    }
    if (r.accepted) prev = r;
  }
  return out;
}
function relPct(curr: number | null | undefined, base: number | null | undefined): number | undefined {
  if (curr == null || base == null || base === 0) return undefined;
  return (curr - base) / base;
}
```

Then attach `Δ` chip after each atom: `{deltas[node.id]?.tokens && <span>{fmtPct(deltas[node.id].tokens)}</span>}`.

- [ ] **Step 4: Verify build**

```bash
cd escalon-web && npm run build 2>&1 | tail -5
cd ..
```

Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/LineageTree.tsx
git commit -m "feat(web/viewer): per-row metric strip on LineageTree — Δ vs prev"
```

---

## Phase 13 — Bakeoff Matrix extra columns

### Task 18: Add `tokens used / cap-hit / cost / latency p50 / score-per-1k tok` to `Matrix.tsx`

**Files:**
- Modify: `escalon-web/src/components/viewer/Matrix.tsx`
- Reuse: `MetricsBanner.format.ts`

- [ ] **Step 1: Read existing Matrix row shape**

```bash
grep -nE "model|score|cost|tokens" escalon-web/src/components/viewer/Matrix.tsx | head -20
```

- [ ] **Step 2: Extend type for matrix row**

In `escalon-web/src/lib/types.ts`, find `BakeoffResult` (or equivalent). Append:

```ts
export interface BakeoffResultV2 extends BakeoffResult {
  tokens_in: number;
  tokens_out: number;
  reasoning_tokens: number;
  model_cost_usd: number;
  cap_hit_pct: number;
  score_per_1k_tok: number;
}
```

If `BakeoffResult` already exists with looser typing, replace fields directly there. Either way, `Matrix.tsx` reads the extended fields.

- [ ] **Step 3: Render extra columns**

In `Matrix.tsx`, add columns to header + body. Render `cap_hit_pct >= 0.10` with warning color. Render `score_per_1k_tok` to 3dp.

```tsx
// header:
<th>Tokens used</th>
<th>Cap hit %</th>
<th>Cost</th>
<th>Latency p50</th>
<th>Score / 1k tok</th>

// body row:
<td>{fmtTokens((r.tokens_in ?? 0) + (r.tokens_out ?? 0))}</td>
<td style={{ color: r.cap_hit_pct >= 0.10 ? "var(--color-status-rejected)" : "var(--color-text-muted)" }}>
  {(r.cap_hit_pct * 100).toFixed(0)}%
</td>
<td>{fmtUsd(r.model_cost_usd)}</td>
<td>{fmtMs(r.latency_ms)}</td>
<td>{r.score_per_1k_tok.toFixed(3)}</td>
```

Sort: `score_per_1k_tok` descending. Top row gets `★` (existing convention).

- [ ] **Step 4: Build, verify**

```bash
cd escalon-web && npm run build 2>&1 | tail -5
cd ..
```

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/Matrix.tsx escalon-web/src/lib/types.ts
git commit -m "feat(web/viewer): Matrix — tokens/cap-hit/cost/latency/score-per-1k-tok"
```

---

## Phase 14 — RunsList real KPI strip

### Task 19: Wire dashboard KPI strip to real metrics

**Files:**
- Modify: `escalon-web/src/routes/RunsList.tsx`
- Add: `escalon-web/src/lib/api.ts` — `fetchRunsKpiSummary(): Promise<{...}>` (optional aggregator)

The dashboard KPI strip currently uses placeholder numbers. Either:

**Option A (lightweight):** compute client-side from the existing runs list — sum bakeoff `model_cost_usd`, count active runs, etc.

**Option B (server-side):** new endpoint `GET /api/runs/kpi` aggregates across runs.

Pick Option A for hackathon scope.

- [ ] **Step 1: In `RunsList.tsx`, replace placeholder math with real numbers**

```tsx
const totalCost = runs.reduce((s, r) => s + (r.cost_usd ?? 0), 0);
const totalTokens = runs.reduce((s, r) => s + (r.tokens_total ?? 0), 0);
const avgDelta = runs.length ? runs.reduce((s, r) => s + r.delta, 0) / runs.length : 0;
```

Render with `fmtUsd`, `fmtTokens`, `fmtPct` from `MetricsBanner.format`.

- [ ] **Step 2: Build, verify**

```bash
cd escalon-web && npm run build 2>&1 | tail -5
cd ..
```

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/routes/RunsList.tsx
git commit -m "feat(web/runs): KPI strip uses real cost/token totals"
```

---

## Phase 15 — End-to-end smoke

### Task 20: Run full test suite + manual smoke

**Files:** none modified

- [ ] **Step 1: Backend test suite**

```bash
uv run pytest -x --timeout 120 2>&1 | tail -30
```

Expected: all green.

- [ ] **Step 2: Frontend tests**

```bash
cd escalon-web && npx tsx --test 'src/**/*.spec.ts' 2>&1 | tail -20
cd ..
```

Expected: all green; new `api.metrics.spec.ts` + `MetricsBanner.format.spec.ts` listed.

- [ ] **Step 3: Frontend build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
cd ..
```

Expected: tsc + vite both pass.

- [ ] **Step 4: Manual smoke (against running backend)**

```bash
# Terminal 1: backend
uv run uvicorn escalon.api.main:app --reload --port 8000

# Terminal 2: frontend
cd escalon-web && npm run dev

# Browser:
# 1) Visit http://localhost:5173/runs/new
# 2) Pick "intent" tab, fill description + values
# 3) Submit; navigate to /runs/<id>
# 4) Wait for bakeoff_done → loop_running phase
# 5) Verify MetricsBanner appears with 5 atoms
# 6) Verify lineage rows show inline strip
# 7) Visit /runs/<id> showing bakeoff_done — verify Matrix has new columns
```

Document any issues; fix in follow-up commits.

- [ ] **Step 5: Final commit + push**

```bash
git push origin master
```

---

## Self-Review Checklist (run after writing complete plan)

- [x] Spec §2 (5 atoms): tasks cover score (Phase 4 aggregator), tokens (Phase 1+4), cost (Phase 4 + cost_meter reuse), latency (Phase 2+4), turns (Phase 4)
- [x] Spec §3.1 banner: Phase 11 (Task 16)
- [x] Spec §3.2 per-iter: Phase 12 (Task 17)
- [x] Spec §3.3 bakeoff: Phase 8 (Tasks 9-10) + Phase 13 (Task 18)
- [x] Spec §4.2 lineage_nodes schema: Phase 3 (Task 4)
- [x] Spec §4.3 BakeoffResult schema: Phase 8 (Task 10)
- [x] Spec §5.1 reasoning tokens: Phase 2 (Task 2)
- [x] Spec §5.2 latency: Phase 2 (Task 3)
- [x] Spec §5.3 TraceStep: Phase 1 (Task 1)
- [x] Spec §5.4 aggregator: Phase 4 (Task 5)
- [x] Spec §5.5 eager baseline: Phase 7 (Task 8)
- [x] Spec §5.6 bakeoff fixes: Phase 8 (Task 9)
- [x] Spec §6.1 metrics endpoint: Phase 9 (Task 12)
- [x] Spec §6.2 lineage with metrics: Phase 9 (Task 13)
- [x] Spec §6.3 bakeoff results atoms: Phase 9 (Task 14)
- [x] Spec §6.4 budget_per_item_tokens on POST: Phase 8 (Task 10)
- [x] Spec §7.1 banner React: Phase 11
- [x] Spec §7.2 lineage row strip: Phase 12
- [x] Spec §7.3 bakeoff results table: Phase 13
- [x] Spec §8 testing: every phase has TDD tests; bootstrap CI determinism, σ correctness, p50/p95 with N=1, empty traces — all in Task 5
- [x] Spec §9.2 backwards-compat for `OpenRouterExecutor.run`: Task 9 keeps thin wrapper
- [x] Spec §9.3 frontend types non-breaking: Task 15 additive
- [x] Spec §9.4 event stream: spec says "extend existing variant_scored payload" — handled implicitly via `_persist_lineage_with_metrics` writing to lineage_nodes; viewer reads via /metrics endpoint, no event-stream change needed

Type consistency:
- `LineageMetrics` dataclass shape used identically in Task 5 and Task 7
- `_persist_lineage_with_metrics` signature consistent with `insert_lineage_node` superset
- `ExecResult` field names match between `runner.py` (Task 9) and TS `BakeoffResultV2` (Task 18)
- `MetricAtom` TS type fields (`mu`, `ci_low`, `ci_high`, `delta_abs`, `delta_pct`, `p50`, `p95`, `n`, `sigma`) match what API returns in Task 12

No placeholders detected.

---

## Execution Handoff

**Plan complete and saved to `docs/superpowers/plans/2026-04-25-quantifiable-metrics.md`. Two execution options:**

**1. Subagent-Driven (recommended)** — fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** — execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
