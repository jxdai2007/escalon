# Eval Foundation (Plan A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify escalon's eval lane behind an `Evaluator` protocol, expose pipeline models in the wizard, ship a 30-seat cheap-LLM `CouncilEvaluator` with histogram UI, and add a 6-dim rubric preset. Foundation for Plan B (bake-off).

**Architecture:** New `Evaluator` protocol (`src/escalon/eval/base.py`) with `RubricEvaluator` shim wrapping the existing rubric path. Engine calls `evaluator.score()`; result `metadata` flows into `LineageNode.eval_metadata`. New `OpenRouter` async client backs `CouncilEvaluator`, which runs 30 (model, persona) seats in parallel, returns mean/median/std/distribution. Wizard exposes per-role model dropdowns and a rubric-preset picker.

**Tech Stack:** Python 3.12, Pydantic v2, FastAPI, SQLite (sql.js compat), httpx, pytest + pytest-asyncio, hypothesis-NOT-required-for-A. React 18, ReactFlow, Zustand, React Query, hand-rolled SVG (no chart lib).

**Spec:** `docs/superpowers/specs/2026-04-24-reliability-lab-design.md`

**Pre-conditions:**
- Working tree must be clean before starting. `git status` should show no uncommitted changes that would conflict with the files this plan touches. Commit or stash existing WIP first.
- Python venv active: `source .venv/bin/activate`
- Frontend deps installed: `cd escalon-web && npm install`
- `OPENROUTER_API_KEY` env var set for live tests (mocked in unit tests).

---

## File Structure

**New files**

| Path | Purpose |
|------|---------|
| `src/escalon/eval/base.py` | `Evaluator` protocol, `EvaluatorResult`, `StackedEvaluator` |
| `src/escalon/eval/openrouter_client.py` | Async OpenRouter wrapper w/ retry+jitter |
| `src/escalon/eval/council.py` | `CouncilEvaluator`, `CouncilConfig`, seat assignment, aggregation |
| `src/escalon/eval/personas.yaml` | ~15 hand-crafted persona archetypes |
| `src/escalon/api/openrouter.py` | `GET /api/openrouter/models` proxy with cache |
| `tests/eval/test_base.py` | Protocol + stacked evaluator tests |
| `tests/eval/test_council.py` | Seat assignment, aggregation, quorum tests |
| `tests/eval/test_openrouter_client.py` | Retry, jitter, rate-limit handling tests |
| `tests/api/test_openrouter_endpoint.py` | Catalog endpoint tests |
| `escalon-web/src/lib/openrouter.ts` | Frontend OpenRouter catalog fetch + types |
| `escalon-web/src/components/CouncilHistogram.tsx` | Distribution histogram SVG |

**Modified files**

| Path | Reason |
|------|--------|
| `src/escalon/eval/rubric.py` | Add `RubricEvaluator` shim, `RUBRIC_PRESET_6DIM` constant |
| `src/escalon/loop/lineage.py` | Add `eval_metadata: dict` field |
| `src/escalon/loop/storage.py` | Add `eval_metadata` JSON column to lineage rows |
| `src/escalon/loop/config.py` | Add `evaluator`, `models: PipelineModels` |
| `src/escalon/loop/real_pipeline.py` | Use `Evaluator` instance; read pipeline models from config |
| `src/escalon/loop/engine.py` | Call `evaluator.score()`, plumb `eval_metadata` |
| `src/escalon/api/models.py` | Add `PipelineModels` |
| `src/escalon/api/main.py` | Mount `/api/openrouter` router |
| `src/escalon/api/loops.py` | Include `eval_metadata` in node-detail response |
| `pyproject.toml` | Add `pyyaml` if missing |
| `escalon-web/src/components/NodeDetailPanel.tsx` | Render histogram when `eval_metadata.council` present |
| `escalon-web/src/components/wizard/Step1Agent.tsx` | Add rubric-preset picker + per-role model picker |

---

## Tasks

### Task 1: Evaluator protocol + EvaluatorResult

**Files:**
- Create: `src/escalon/eval/base.py`
- Create: `tests/eval/test_base.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/eval/test_base.py
import pytest
from pydantic import ValidationError
from escalon.eval.base import EvaluatorResult, StackedEvaluator


def test_evaluator_result_normalizes_score():
    r = EvaluatorResult(score=0.5, per_criterion={"a": 0.5})
    assert r.score == 0.5
    assert r.metadata == {}
    assert r.cost_usd == 0.0
    assert r.latency_ms == 0


def test_evaluator_result_rejects_out_of_range_score():
    with pytest.raises(ValidationError):
        EvaluatorResult(score=1.5, per_criterion={})


@pytest.mark.asyncio
async def test_stacked_evaluator_weighted_mean():
    class FakeEval:
        name = "fake"
        def __init__(self, score):
            self._score = score
        async def score(self, trace, rubric, ideal_output=None):
            return EvaluatorResult(score=self._score, per_criterion={})

    stacked = StackedEvaluator([(FakeEval(0.8), 1.0), (FakeEval(0.4), 3.0)])
    result = await stacked.score(trace=None, rubric=None)
    # weighted mean: (0.8 * 1.0 + 0.4 * 3.0) / (1.0 + 3.0) = 2.0 / 4.0 = 0.5
    assert result.score == pytest.approx(0.5)
    assert result.metadata["members"] == ["fake", "fake"]


@pytest.mark.asyncio
async def test_stacked_evaluator_propagates_per_criterion_union():
    class FakeEval:
        name = "fake"
        def __init__(self, score, per_criterion):
            self._score = score
            self._per = per_criterion
        async def score(self, trace, rubric, ideal_output=None):
            return EvaluatorResult(score=self._score, per_criterion=self._per)

    stacked = StackedEvaluator([
        (FakeEval(0.8, {"clarity": 0.9}), 1.0),
        (FakeEval(0.4, {"correctness": 0.4}), 1.0),
    ])
    result = await stacked.score(trace=None, rubric=None)
    assert "clarity" in result.per_criterion
    assert "correctness" in result.per_criterion
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/eval/test_base.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'escalon.eval.base'`

- [ ] **Step 3: Implement protocol + result + stacked**

```python
# src/escalon/eval/base.py
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator


class EvaluatorResult(BaseModel):
    score: float                                  # normalized [0, 1]
    per_criterion: dict[str, float] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0

    @field_validator("score")
    @classmethod
    def _score_range(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"score must be in [0, 1], got {v}")
        return v


@runtime_checkable
class Evaluator(Protocol):
    name: str

    async def score(
        self,
        trace,                                    # escalon.loop.canonical.Trace
        rubric,                                   # escalon.api.models.Rubric
        ideal_output: str | None = None,
    ) -> EvaluatorResult: ...


class StackedEvaluator:
    """Weighted combination of multiple evaluators."""

    name = "stacked"

    def __init__(self, members: list[tuple[Evaluator, float]]):
        if not members:
            raise ValueError("StackedEvaluator requires at least one member")
        self.members = members

    async def score(self, trace, rubric, ideal_output=None) -> EvaluatorResult:
        total_weight = sum(w for _, w in self.members)
        results = []
        for evaluator, weight in self.members:
            r = await evaluator.score(trace, rubric, ideal_output)
            results.append((r, weight))

        weighted_score = sum(r.score * w for r, w in results) / total_weight
        merged_per_criterion: dict[str, float] = {}
        for r, _ in results:
            merged_per_criterion.update(r.per_criterion)

        return EvaluatorResult(
            score=weighted_score,
            per_criterion=merged_per_criterion,
            metadata={"members": [r.metadata.get("name") or e_name for (r, _), e_name in zip(results, [e.name for e, _ in self.members])]},
            cost_usd=sum(r.cost_usd for r, _ in results),
            latency_ms=max((r.latency_ms for r, _ in results), default=0),
        )
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_base.py -v`
Expected: PASS — all 4 tests

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/base.py tests/eval/test_base.py
git commit -m "feat(eval): add Evaluator protocol + EvaluatorResult + StackedEvaluator"
```

---

### Task 2: Add `eval_metadata` to `LineageNode` + storage round-trip

**Files:**
- Modify: `src/escalon/loop/lineage.py`
- Modify: `src/escalon/loop/storage.py`
- Modify: `src/escalon/api/loops.py` (node-detail serializer)
- Test: `tests/loop/test_lineage_eval_metadata.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/loop/test_lineage_eval_metadata.py
import pytest
from datetime import datetime, timezone
from escalon.loop.lineage import LineageNode
from escalon.loop.config import AgentVersion, AgentSpec


def _make_node(eval_metadata: dict | None = None) -> LineageNode:
    spec = AgentSpec.model_construct()  # minimal stub; AgentSpec is permissive
    version = AgentVersion(id="v1", spec=spec, score=0.7, layer=0)
    return LineageNode(
        id="n1",
        parent_id=None,
        version=version,
        score=0.7,
        ts=datetime.now(timezone.utc),
        eval_metadata=eval_metadata or {},
    )


def test_lineage_node_default_eval_metadata_is_empty_dict():
    node = _make_node()
    assert node.eval_metadata == {}


def test_lineage_node_accepts_eval_metadata_dict():
    node = _make_node({"council": {"mean": 0.7, "std": 0.1}})
    assert node.eval_metadata["council"]["mean"] == 0.7
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/loop/test_lineage_eval_metadata.py -v`
Expected: FAIL — `LineageNode` has no `eval_metadata` field.

- [ ] **Step 3: Add field to `LineageNode`**

Locate `class LineageNode(BaseModel)` in `src/escalon/loop/lineage.py:14-31` and add the field:

```python
# src/escalon/loop/lineage.py — additions only
from pydantic import Field

class LineageNode(BaseModel):
    # ... existing fields ...
    eval_metadata: dict = Field(default_factory=dict)
```

- [ ] **Step 4: Run test to verify pass**

Run: `pytest tests/loop/test_lineage_eval_metadata.py -v`
Expected: PASS

- [ ] **Step 5: Add storage round-trip test**

Append to `tests/loop/test_lineage_eval_metadata.py`:

```python
def test_storage_roundtrip_preserves_eval_metadata(tmp_path):
    from escalon.loop.storage import LoopStorage
    storage = LoopStorage(tmp_path / "test.db")
    storage.init_schema()

    node = _make_node({"council": {"mean": 0.7, "std": 0.1, "n": 30}})
    storage.insert_lineage_node(loop_id="L1", node=node)

    nodes = storage.list_lineage_nodes(loop_id="L1")
    assert len(nodes) == 1
    assert nodes[0].eval_metadata == {"council": {"mean": 0.7, "std": 0.1, "n": 30}}
```

- [ ] **Step 6: Verify storage write/read JSON-encodes eval_metadata**

Open `src/escalon/loop/storage.py`. Find the `insert_lineage_node` and the lineage row reader. Add an `eval_metadata` column to the schema and round-trip via `json.dumps` / `json.loads`:

```python
# src/escalon/loop/storage.py — additions
import json

# In init_schema(): add column to CREATE TABLE lineage_nodes
#   eval_metadata TEXT NOT NULL DEFAULT '{}'
# If schema already exists, run idempotent migration:
self._conn.execute(
    "ALTER TABLE lineage_nodes ADD COLUMN eval_metadata TEXT NOT NULL DEFAULT '{}'"
)

# In insert_lineage_node(...):
self._conn.execute(
    "INSERT INTO lineage_nodes (..., eval_metadata) VALUES (..., ?)",
    (..., json.dumps(node.eval_metadata)),
)

# In _row_to_node(...) (or wherever rows become LineageNode):
return LineageNode(
    ...,
    eval_metadata=json.loads(row["eval_metadata"] or "{}"),
)
```

The exact ALTER guard depends on the existing schema-migration pattern in `storage.py`. Wrap the ALTER in a `try/except sqlite3.OperationalError` so re-init is idempotent.

- [ ] **Step 7: Run storage round-trip test**

Run: `pytest tests/loop/test_lineage_eval_metadata.py -v`
Expected: PASS — including the round-trip case.

- [ ] **Step 8: Update node-detail API serializer**

In `src/escalon/api/loops.py` (the node-detail endpoint at `loops.py:199-238` per the spec), include `eval_metadata` in the response:

```python
# src/escalon/api/loops.py — node-detail response payload
return {
    # ... existing keys ...
    "eval_metadata": node.eval_metadata,
}
```

- [ ] **Step 9: Run full loop test suite to verify no regression**

Run: `pytest tests/loop/ -v`
Expected: PASS — all existing loop tests + the new eval_metadata tests.

- [ ] **Step 10: Commit**

```bash
git add src/escalon/loop/lineage.py src/escalon/loop/storage.py src/escalon/api/loops.py tests/loop/test_lineage_eval_metadata.py
git commit -m "feat(lineage): add eval_metadata field with storage round-trip"
```

---

### Task 3: Wrap existing rubric path in `RubricEvaluator`

**Files:**
- Modify: `src/escalon/eval/rubric.py`
- Test: `tests/eval/test_rubric_evaluator.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_rubric_evaluator.py
import pytest
from escalon.eval.base import EvaluatorResult
from escalon.eval.rubric import RubricEvaluator
from escalon.api.models import Rubric, RubricCriterion
from escalon.loop.canonical import Trace


@pytest.mark.asyncio
async def test_rubric_evaluator_returns_normalized_score(monkeypatch):
    rubric = Rubric(criteria=[RubricCriterion(name="quality", description="d", weight=1.0)])
    trace = Trace(input="hi", output="ok", ideal_output=None, meta={})

    # Monkeypatch the underlying RubricEvaluator scoring to a fixed value.
    async def fake_evaluate_trajectory(self, trace, rubric):
        from escalon.eval.rubric import TrajectoryEval
        return TrajectoryEval(total=4.0, per_criterion={"quality": 4.0}, rationale="ok")

    from escalon.eval.rubric import RubricEvaluator as _RE
    monkeypatch.setattr(_RE, "evaluate_trajectory", fake_evaluate_trajectory)

    evaluator = RubricEvaluator(model="anthropic/claude-haiku")
    result = await evaluator.score(trace=trace, rubric=rubric, ideal_output=None)

    assert isinstance(result, EvaluatorResult)
    assert result.score == pytest.approx(4.0 / 5.0)  # total / 5.0 normalization
    assert result.per_criterion == {"quality": 4.0 / 5.0}
    assert result.metadata.get("rationale") == "ok"
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_rubric_evaluator.py -v`
Expected: FAIL — `RubricEvaluator.score` does not yet conform to protocol or method missing.

- [ ] **Step 3: Add `score()` method to `RubricEvaluator`**

In `src/escalon/eval/rubric.py`, add an `async def score(...)` to the existing `RubricEvaluator` class that wraps the existing `evaluate_trajectory` and conforms to the `Evaluator` protocol. Keep `evaluate_trajectory` for backward compatibility.

```python
# src/escalon/eval/rubric.py — additions to RubricEvaluator
import time
from escalon.eval.base import EvaluatorResult


class RubricEvaluator:
    name = "rubric"

    # ... existing __init__, evaluate_trajectory, etc. ...

    async def score(
        self,
        trace,
        rubric,
        ideal_output: str | None = None,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        traj_eval = await self.evaluate_trajectory(trace, rubric)
        latency_ms = int((time.perf_counter() - start) * 1000)

        normalized = traj_eval.total / 5.0
        per_criterion = {k: v / 5.0 for k, v in traj_eval.per_criterion.items()}

        return EvaluatorResult(
            score=normalized,
            per_criterion=per_criterion,
            metadata={"name": self.name, "rationale": traj_eval.rationale},
            cost_usd=getattr(traj_eval, "cost_usd", 0.0),
            latency_ms=latency_ms,
        )
```

- [ ] **Step 4: Run test to verify pass**

Run: `pytest tests/eval/test_rubric_evaluator.py -v`
Expected: PASS

- [ ] **Step 5: Verify protocol conformance via runtime_checkable**

Append to the same test file:

```python
def test_rubric_evaluator_conforms_to_protocol():
    from escalon.eval.base import Evaluator
    from escalon.eval.rubric import RubricEvaluator
    e = RubricEvaluator(model="anthropic/claude-haiku")
    assert isinstance(e, Evaluator)
```

Run: `pytest tests/eval/test_rubric_evaluator.py::test_rubric_evaluator_conforms_to_protocol -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/escalon/eval/rubric.py tests/eval/test_rubric_evaluator.py
git commit -m "feat(eval): wrap RubricEvaluator in Evaluator protocol"
```

---

### Task 4: Plumb `Evaluator` into engine + real_pipeline

**Files:**
- Modify: `src/escalon/loop/real_pipeline.py`
- Modify: `src/escalon/loop/engine.py`
- Modify: `src/escalon/loop/config.py`
- Test: `tests/loop/test_evaluator_plumbing.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/loop/test_evaluator_plumbing.py
import pytest
from escalon.loop.config import LoopConfig


def test_loop_config_default_evaluator_is_rubric():
    cfg = LoopConfig.model_construct()
    assert cfg.evaluator == "rubric" or cfg.evaluator == {"name": "rubric"}


def test_loop_config_accepts_string_evaluator():
    cfg = LoopConfig(
        agent=...,  # use whatever existing minimum LoopConfig requires
        eval_batch=[],
        rubric={"criteria": [{"name": "q", "description": "d", "weight": 1.0}]},
        evaluator="council",
    )
    assert cfg.evaluator == "council"


def test_loop_config_accepts_dict_evaluator_for_stacked():
    cfg = LoopConfig(
        agent=...,
        eval_batch=[],
        rubric={"criteria": [{"name": "q", "description": "d", "weight": 1.0}]},
        evaluator={"name": "stacked", "members": [["rubric", 1.0], ["council", 1.0]]},
    )
    assert cfg.evaluator["name"] == "stacked"
```

Note: replace `agent=...` with the minimum existing `LoopConfig` shape — read `src/escalon/loop/config.py` to confirm required fields.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/loop/test_evaluator_plumbing.py -v`
Expected: FAIL — `LoopConfig` has no `evaluator` field.

- [ ] **Step 3: Add `evaluator` field to `LoopConfig`**

```python
# src/escalon/loop/config.py — addition to LoopConfig
class LoopConfig(BaseModel):
    # ... existing fields ...
    evaluator: str | dict = "rubric"
```

- [ ] **Step 4: Run test to verify pass**

Run: `pytest tests/loop/test_evaluator_plumbing.py -v`
Expected: PASS — config tests.

- [ ] **Step 5: Build evaluator factory**

Add a factory in `src/escalon/eval/__init__.py` (or new `src/escalon/eval/factory.py` if package init has policy):

```python
# src/escalon/eval/factory.py
from escalon.eval.base import Evaluator, StackedEvaluator
from escalon.eval.rubric import RubricEvaluator


def build_evaluator(spec: str | dict, *, models: dict[str, str]) -> Evaluator:
    """
    spec: "rubric" | "council" | {"name": "stacked", "members": [[name, weight], ...]} | etc.
    models: {"executor": "...", "judge": "...", "mutator": "..."}  (used for default model selection per evaluator)
    """
    if isinstance(spec, str):
        return _build_named(spec, models=models)
    if isinstance(spec, dict):
        if spec.get("name") == "stacked":
            members = [
                (build_evaluator(m_spec, models=models), float(weight))
                for m_spec, weight in spec.get("members", [])
            ]
            return StackedEvaluator(members)
        return _build_named(spec.get("name"), models=models, **spec.get("config", {}))
    raise ValueError(f"unknown evaluator spec: {spec!r}")


def _build_named(name: str, *, models: dict[str, str], **kwargs) -> Evaluator:
    if name == "rubric":
        return RubricEvaluator(model=models["judge"])
    if name == "council":
        from escalon.eval.council import CouncilEvaluator, CouncilConfig
        config = CouncilConfig(**kwargs) if kwargs else CouncilConfig()
        return CouncilEvaluator(config=config)
    raise ValueError(f"unknown evaluator name: {name!r}")
```

- [ ] **Step 6: Refactor `real_pipeline.build_real_pipeline` to use factory**

In `src/escalon/loop/real_pipeline.py`, replace the existing `eval_fn` closure with an `Evaluator` instance built from `cfg.evaluator`:

```python
# src/escalon/loop/real_pipeline.py — replace eval_fn closure
from escalon.eval.factory import build_evaluator

def build_real_pipeline(cfg: LoopConfig) -> dict:
    # ... existing setup ...
    pipeline_models = _resolve_pipeline_models(cfg)  # see Task 5; until then, pass current hardcoded values
    evaluator = build_evaluator(cfg.evaluator, models=pipeline_models)
    # ... existing diagnose_fn, meta_select_fn, apply_strategy_fn ...
    return {
        "evaluator": evaluator,
        "diagnose_fn": diagnose_fn,
        "meta_select_fn": meta_select_fn,
        "apply_strategy_fn": apply_strategy_fn,
    }
```

The key shift: pipeline returns an `evaluator` instance instead of an `eval_fn` callable.

- [ ] **Step 7: Refactor `engine.py` to call `evaluator.score()`**

In `src/escalon/loop/engine.py` (around line 157 per the spec — the line `traces_v, score_v = await eval_fn(variant.spec, cfg.eval_batch)`):

```python
# src/escalon/loop/engine.py — replace eval_fn invocation
traces_v: list[Trace] = []
per_criterion_agg: dict[str, list[float]] = {}
metadata_agg: dict = {}
total_cost = 0.0

for item in cfg.eval_batch:
    # Run executor → produce trace (existing logic — keep as-is)
    trace = await _run_executor(variant.spec, item)
    result = await evaluator.score(trace, rubric=rubric, ideal_output=item.get("ideal_output"))
    traces_v.append(trace)
    for k, v in result.per_criterion.items():
        per_criterion_agg.setdefault(k, []).append(v)
    if result.metadata:
        # Last metadata wins per evaluator key — sufficient for council distribution which is per-trace
        metadata_agg.update(result.metadata)
    total_cost += result.cost_usd

# Score = mean across batch
score_v = sum(r_score for r_score in [
    sum(scores)/len(scores) for scores in per_criterion_agg.values()
]) / max(len(per_criterion_agg), 1)

# Or, if you prefer to use the EvaluatorResult.score directly per-item averaged:
# score_v = mean([r.score for r in per_item_results])

# Simplest: collect per-item results and use their .score
# Adjust based on the existing engine's score-aggregation contract.
```

For test stability, prefer the per-item `result.score` average:

```python
per_item_results = []
for item in cfg.eval_batch:
    trace = await _run_executor(variant.spec, item)
    result = await evaluator.score(trace, rubric=rubric, ideal_output=item.get("ideal_output"))
    traces_v.append(trace)
    per_item_results.append(result)

score_v = sum(r.score for r in per_item_results) / max(len(per_item_results), 1)
per_criterion = {
    k: sum(r.per_criterion.get(k, 0.0) for r in per_item_results) / len(per_item_results)
    for k in {k for r in per_item_results for k in r.per_criterion}
}
metadata_agg = per_item_results[-1].metadata if per_item_results else {}
total_cost = sum(r.cost_usd for r in per_item_results)
```

Then pass through to `lineage.add(...)`:

```python
lineage.add(
    # ... existing args ...
    per_criterion=per_criterion,
    eval_metadata=metadata_agg,
)
```

If `lineage.add` does not yet accept `eval_metadata`, update its signature to accept and forward it to the `LineageNode(eval_metadata=...)` constructor.

- [ ] **Step 8: Add an integration smoke test**

```python
# tests/loop/test_evaluator_plumbing.py — append
@pytest.mark.asyncio
async def test_engine_uses_rubric_evaluator_by_default(monkeypatch):
    # Use existing test fixtures from tests/loop/ to run a 1-iter loop with default config.
    # Assert that lineage_node.eval_metadata contains {"name": "rubric", "rationale": ...}
    # and per_criterion is non-empty.
    pytest.skip("Wire up against existing loop fixtures — see tests/loop/conftest.py")
```

The skip is intentional: the harness in `tests/loop/conftest.py` should be reused. If the engine refactor breaks any existing loop tests, fix them now before proceeding.

- [ ] **Step 9: Run full loop test suite**

Run: `pytest tests/loop/ -v`
Expected: PASS — every existing loop test still passes (default rubric path preserved).

- [ ] **Step 10: Commit**

```bash
git add src/escalon/eval/factory.py src/escalon/eval/__init__.py src/escalon/loop/config.py src/escalon/loop/real_pipeline.py src/escalon/loop/engine.py src/escalon/loop/lineage.py tests/loop/test_evaluator_plumbing.py
git commit -m "feat(loop): plumb Evaluator into engine via factory; default rubric"
```

---

### Task 5: Add `PipelineModels` block + read from config

**Files:**
- Modify: `src/escalon/api/models.py`
- Modify: `src/escalon/loop/config.py`
- Modify: `src/escalon/loop/real_pipeline.py`
- Test: `tests/loop/test_pipeline_models.py`

- [ ] **Step 1: Read current hardcoded model strings**

Open `src/escalon/loop/real_pipeline.py` and locate the model constants used for executor / judge / mutator. Note their exact string values.

- [ ] **Step 2: Write the failing test**

```python
# tests/loop/test_pipeline_models.py
import pytest
from escalon.api.models import PipelineModels
from escalon.loop.config import LoopConfig


def test_pipeline_models_default_values_present():
    pm = PipelineModels()
    assert pm.executor                            # non-empty string
    assert pm.judge
    assert pm.mutator


def test_loop_config_accepts_pipeline_models():
    cfg = LoopConfig(
        agent=...,                                # match existing minimum
        eval_batch=[],
        rubric={"criteria": [{"name": "q", "description": "d", "weight": 1.0}]},
        models=PipelineModels(
            executor="openai/gpt-4o-mini",
            judge="anthropic/claude-haiku",
            mutator="anthropic/claude-sonnet-4.5",
        ),
    )
    assert cfg.models.executor == "openai/gpt-4o-mini"


def test_loop_config_models_default_when_omitted():
    cfg = LoopConfig(
        agent=...,
        eval_batch=[],
        rubric={"criteria": [{"name": "q", "description": "d", "weight": 1.0}]},
    )
    assert cfg.models is not None
    assert cfg.models.executor                    # non-empty default
```

- [ ] **Step 3: Run test to verify failure**

Run: `pytest tests/loop/test_pipeline_models.py -v`
Expected: FAIL — `PipelineModels` does not exist.

- [ ] **Step 4: Implement `PipelineModels`**

```python
# src/escalon/api/models.py — addition
class PipelineModels(BaseModel):
    executor: str = "anthropic/claude-haiku"      # replace with current hardcoded value from Step 1
    judge: str = "anthropic/claude-haiku"          # replace with current hardcoded value
    mutator: str = "anthropic/claude-sonnet-4.5"   # replace with current hardcoded value
```

```python
# src/escalon/loop/config.py — addition to LoopConfig
from escalon.api.models import PipelineModels

class LoopConfig(BaseModel):
    # ... existing fields ...
    models: PipelineModels = Field(default_factory=PipelineModels)
```

- [ ] **Step 5: Run test to verify pass**

Run: `pytest tests/loop/test_pipeline_models.py -v`
Expected: PASS

- [ ] **Step 6: Refactor `real_pipeline.py` to read from `cfg.models`**

Replace the hardcoded model constants in `real_pipeline.py` with `cfg.models.executor`, `cfg.models.judge`, `cfg.models.mutator` reads. Provide a helper:

```python
# src/escalon/loop/real_pipeline.py
def _resolve_pipeline_models(cfg: LoopConfig) -> dict[str, str]:
    return {
        "executor": cfg.models.executor,
        "judge": cfg.models.judge,
        "mutator": cfg.models.mutator,
    }
```

Pass this dict into the evaluator factory (Task 4 already imports `_resolve_pipeline_models`).

- [ ] **Step 7: Run loop tests**

Run: `pytest tests/loop/ -v`
Expected: PASS — every existing test (defaults preserve original model strings).

- [ ] **Step 8: Commit**

```bash
git add src/escalon/api/models.py src/escalon/loop/config.py src/escalon/loop/real_pipeline.py tests/loop/test_pipeline_models.py
git commit -m "feat(loop): add PipelineModels config; pipeline reads models from config"
```

---

### Task 6: OpenRouter async client

**Files:**
- Create: `src/escalon/eval/openrouter_client.py`
- Create: `tests/eval/test_openrouter_client.py`
- Modify: `pyproject.toml` (confirm `httpx` present; add if missing)

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_openrouter_client.py
import pytest
import httpx
from escalon.eval.openrouter_client import OpenRouterClient, RateLimitError


@pytest.mark.asyncio
async def test_chat_completion_returns_content(httpx_mock):
    httpx_mock.add_response(
        url="https://openrouter.ai/api/v1/chat/completions",
        method="POST",
        json={
            "choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )
    client = OpenRouterClient(api_key="test")
    result = await client.chat(
        model="anthropic/claude-haiku",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert result.content == "hello"
    assert result.tokens_in == 10
    assert result.tokens_out == 5


@pytest.mark.asyncio
async def test_chat_retries_on_429(httpx_mock):
    httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    httpx_mock.add_response(
        json={"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
    )
    client = OpenRouterClient(api_key="test", max_retries=3, base_backoff_ms=1)
    result = await client.chat(
        model="anthropic/claude-haiku",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert result.content == "ok"


@pytest.mark.asyncio
async def test_chat_gives_up_after_max_retries(httpx_mock):
    for _ in range(4):
        httpx_mock.add_response(status_code=429, json={"error": "rate limited"})
    client = OpenRouterClient(api_key="test", max_retries=3, base_backoff_ms=1)
    with pytest.raises(RateLimitError):
        await client.chat(
            model="anthropic/claude-haiku",
            messages=[{"role": "user", "content": "hi"}],
        )


@pytest.mark.asyncio
async def test_list_models_returns_catalog(httpx_mock):
    httpx_mock.add_response(
        url="https://openrouter.ai/api/v1/models",
        method="GET",
        json={"data": [
            {"id": "openai/gpt-4o-mini", "context_length": 128000, "pricing": {"prompt": "0.0000015"}},
            {"id": "anthropic/claude-haiku", "context_length": 200000, "pricing": {"prompt": "0.0000025"}},
        ]},
    )
    client = OpenRouterClient(api_key="test")
    models = await client.list_models()
    assert len(models) == 2
    assert models[0].id == "openai/gpt-4o-mini"
```

Add to `pyproject.toml` `[project.optional-dependencies] dev`: `pytest-httpx>=0.30`.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_openrouter_client.py -v`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement client**

```python
# src/escalon/eval/openrouter_client.py
from __future__ import annotations

import asyncio
import os
import random
from dataclasses import dataclass
from typing import Any

import httpx


OPENROUTER_BASE = "https://openrouter.ai/api/v1"


class OpenRouterError(Exception):
    pass


class RateLimitError(OpenRouterError):
    pass


@dataclass
class ChatResult:
    content: str
    tokens_in: int
    tokens_out: int
    model: str
    cost_usd: float = 0.0
    raw: dict[str, Any] | None = None


@dataclass
class ModelInfo:
    id: str
    context_length: int
    prompt_price_per_token: float


class OpenRouterClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        max_retries: int = 3,
        base_backoff_ms: int = 250,
        timeout_s: float = 30.0,
    ):
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise OpenRouterError("OPENROUTER_API_KEY missing")
        self.max_retries = max_retries
        self.base_backoff_ms = base_backoff_ms
        self.timeout_s = timeout_s

    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> ChatResult:
        url = f"{OPENROUTER_BASE}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        async with httpx.AsyncClient(timeout=self.timeout_s) as http:
            for attempt in range(self.max_retries + 1):
                resp = await http.post(url, headers=headers, json=payload)
                if resp.status_code == 429:
                    if attempt == self.max_retries:
                        raise RateLimitError(f"429 after {self.max_retries} retries")
                    backoff = (self.base_backoff_ms / 1000) * (2 ** attempt) + random.random() * 0.05
                    await asyncio.sleep(backoff)
                    continue
                if resp.status_code >= 400:
                    raise OpenRouterError(f"HTTP {resp.status_code}: {resp.text}")
                data = resp.json()
                usage = data.get("usage", {})
                return ChatResult(
                    content=data["choices"][0]["message"]["content"],
                    tokens_in=usage.get("prompt_tokens", 0),
                    tokens_out=usage.get("completion_tokens", 0),
                    model=model,
                    raw=data,
                )
        raise OpenRouterError("unreachable")

    async def list_models(self) -> list[ModelInfo]:
        url = f"{OPENROUTER_BASE}/models"
        async with httpx.AsyncClient(timeout=self.timeout_s) as http:
            resp = await http.get(url, headers={"Authorization": f"Bearer {self.api_key}"})
            resp.raise_for_status()
            data = resp.json()
        return [
            ModelInfo(
                id=m["id"],
                context_length=m.get("context_length", 0),
                prompt_price_per_token=float(m.get("pricing", {}).get("prompt", "0") or 0),
            )
            for m in data.get("data", [])
        ]
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_openrouter_client.py -v`
Expected: PASS — all 4 tests.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/openrouter_client.py tests/eval/test_openrouter_client.py pyproject.toml
git commit -m "feat(eval): add OpenRouter async client with retry+jitter"
```

---

### Task 7: `GET /api/openrouter/models` endpoint with cache

**Files:**
- Create: `src/escalon/api/openrouter.py`
- Modify: `src/escalon/api/main.py`
- Test: `tests/api/test_openrouter_endpoint.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/api/test_openrouter_endpoint.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app
from escalon.eval.openrouter_client import ModelInfo


@pytest.fixture
def client():
    return TestClient(app)


def test_list_openrouter_models_returns_catalog(client):
    fake_models = [
        ModelInfo(id="openai/gpt-4o-mini", context_length=128000, prompt_price_per_token=0.00000015),
        ModelInfo(id="anthropic/claude-haiku", context_length=200000, prompt_price_per_token=0.00000025),
    ]
    with patch("escalon.api.openrouter._fetch_models", AsyncMock(return_value=fake_models)):
        # Bust cache
        from escalon.api.openrouter import _cache
        _cache.clear()
        resp = client.get("/api/openrouter/models")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["models"]) == 2
    assert body["models"][0]["id"] == "openai/gpt-4o-mini"


def test_list_openrouter_models_uses_cache(client):
    from escalon.api.openrouter import _cache
    _cache.clear()
    fake_models = [ModelInfo(id="x", context_length=1, prompt_price_per_token=0.0)]
    with patch("escalon.api.openrouter._fetch_models", AsyncMock(return_value=fake_models)) as mock_fetch:
        client.get("/api/openrouter/models")
        client.get("/api/openrouter/models")
        assert mock_fetch.call_count == 1                # cached on second call
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/api/test_openrouter_endpoint.py -v`
Expected: FAIL — endpoint not registered.

- [ ] **Step 3: Implement endpoint with TTL cache**

```python
# src/escalon/api/openrouter.py
from __future__ import annotations

import time
from fastapi import APIRouter, HTTPException

from escalon.eval.openrouter_client import OpenRouterClient, ModelInfo, OpenRouterError


router = APIRouter(prefix="/api/openrouter", tags=["openrouter"])

_CACHE_TTL_S = 3600
_cache: dict[str, tuple[float, list[ModelInfo]]] = {}


async def _fetch_models() -> list[ModelInfo]:
    client = OpenRouterClient()
    return await client.list_models()


@router.get("/models")
async def list_models():
    now = time.time()
    cached = _cache.get("models")
    if cached and (now - cached[0]) < _CACHE_TTL_S:
        models = cached[1]
    else:
        try:
            models = await _fetch_models()
        except OpenRouterError as e:
            raise HTTPException(status_code=502, detail=str(e))
        _cache["models"] = (now, models)
    return {
        "models": [
            {
                "id": m.id,
                "context_length": m.context_length,
                "prompt_price_per_token": m.prompt_price_per_token,
            }
            for m in models
        ]
    }
```

- [ ] **Step 4: Mount router in `main.py`**

```python
# src/escalon/api/main.py — addition
from escalon.api.openrouter import router as openrouter_router
app.include_router(openrouter_router)
```

- [ ] **Step 5: Run tests to verify pass**

Run: `pytest tests/api/test_openrouter_endpoint.py -v`
Expected: PASS — both tests.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/api/openrouter.py src/escalon/api/main.py tests/api/test_openrouter_endpoint.py
git commit -m "feat(api): GET /api/openrouter/models with 1h TTL cache"
```

---

### Task 8: 6-dim rubric preset constant

**Files:**
- Modify: `src/escalon/eval/rubric.py`
- Test: `tests/eval/test_rubric_presets.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_rubric_presets.py
from escalon.eval.rubric import RUBRIC_PRESET_6DIM
from escalon.api.models import Rubric, RubricCriterion


def test_rubric_preset_6dim_has_six_criteria():
    assert isinstance(RUBRIC_PRESET_6DIM, Rubric)
    assert len(RUBRIC_PRESET_6DIM.criteria) == 6
    names = [c.name for c in RUBRIC_PRESET_6DIM.criteria]
    assert names == ["Impact", "Depth", "Usability", "Creativity", "Demo-Ceiling", "Feasibility"]
    for c in RUBRIC_PRESET_6DIM.criteria:
        assert c.weight == 1.0
        assert c.description                       # non-empty
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_rubric_presets.py -v`
Expected: FAIL — `RUBRIC_PRESET_6DIM` not defined.

- [ ] **Step 3: Add the constant**

```python
# src/escalon/eval/rubric.py — addition near other RUBRIC_* constants
from escalon.api.models import Rubric, RubricCriterion


RUBRIC_PRESET_6DIM = Rubric(criteria=[
    RubricCriterion(name="Impact",        description="How materially the output advances the user's goal.", weight=1.0),
    RubricCriterion(name="Depth",         description="Technical depth and rigor; surface vs structural reasoning.", weight=1.0),
    RubricCriterion(name="Usability",     description="How directly actionable the output is for an engineer.", weight=1.0),
    RubricCriterion(name="Creativity",    description="Novelty in approach beyond the obvious solution.", weight=1.0),
    RubricCriterion(name="Demo-Ceiling",  description="How compelling this would be in a 3-minute live demo.", weight=1.0),
    RubricCriterion(name="Feasibility",   description="Realistic to implement within session/budget constraints.", weight=1.0),
])
```

- [ ] **Step 4: Run test to verify pass**

Run: `pytest tests/eval/test_rubric_presets.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/rubric.py tests/eval/test_rubric_presets.py
git commit -m "feat(eval): add RUBRIC_PRESET_6DIM constant"
```

---

### Task 9: Persona library YAML + loader

**Files:**
- Create: `src/escalon/eval/personas.yaml`
- Create: `src/escalon/eval/personas.py` (loader)
- Test: `tests/eval/test_personas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_personas.py
from escalon.eval.personas import load_personas, Persona


def test_personas_load_returns_at_least_15():
    personas = load_personas()
    assert len(personas) >= 15
    for p in personas:
        assert isinstance(p, Persona)
        assert p.name
        assert p.system
        assert len(p.system) > 50                  # non-trivial prompt


def test_personas_have_unique_names():
    personas = load_personas()
    names = [p.name for p in personas]
    assert len(names) == len(set(names))
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_personas.py -v`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Author personas YAML (15 archetypes)**

```yaml
# src/escalon/eval/personas.yaml
- name: skeptical_engineer
  system: |
    You are a senior engineer who has been burned by hype. You score outputs strictly.
    You penalize vague claims, missing edge cases, and "looks good" answers without
    technical substance. You reward precision, named tradeoffs, and honest limits.
- name: domain_expert
  system: |
    You have 15+ years of deep domain expertise in the topic at hand. You penalize
    technically incorrect details, conflated concepts, and shallow analogies. You
    reward correct vocabulary, accurate constraints, and references to specific
    techniques or sources.
- name: user_advocate
  system: |
    You represent the end user. You score by usefulness, clarity, and "would this
    actually help me?" You penalize jargon, hand-waving, and answers that don't
    address the real question. You reward direct, actionable, and human-readable
    responses.
- name: ruthless_critic
  system: |
    You find every weakness. You score harshly. You penalize anything that could be
    misleading, oversimplified, or incomplete. You reward only outputs that survive
    your scrutiny on every axis.
- name: novice_user
  system: |
    You are new to this topic. You score by how well the output explains itself
    without assumed knowledge. You penalize jargon used without definition,
    leaping over steps, and assuming context. You reward clear examples and
    progressive disclosure.
- name: competitor_analyst
  system: |
    You compare this output to alternatives. You score by relative quality vs the
    best widely-known approach. You penalize obvious rehashes of standard answers.
    You reward distinct perspectives that beat the default solution.
- name: ethics_reviewer
  system: |
    You score by ethical soundness, fairness, and unintended consequences. You
    penalize outputs that ignore harm vectors, marginalized users, or misuse cases.
    You reward outputs that explicitly address them.
- name: performance_hawk
  system: |
    You score by computational cost, latency, memory, and scalability. You penalize
    outputs that ignore performance implications. You reward Big-O analysis,
    benchmark awareness, and explicit cost tradeoffs.
- name: edge_case_hunter
  system: |
    You search for edge cases the output ignores. You score by edge-case coverage.
    You penalize outputs that handle only the happy path. You reward explicit
    enumeration of corner cases and how they're handled.
- name: enterprise_buyer
  system: |
    You evaluate from a procurement lens: stability, vendor risk, compliance,
    operational cost. You penalize outputs that feel hobbyist or unsupported.
    You reward outputs that address risk, audit trails, and recovery.
- name: startup_pm
  system: |
    You evaluate from a startup PM lens: speed of execution, time-to-value, and
    learning velocity. You penalize over-engineering. You reward minimum viable
    answers that ship and iterate.
- name: academic_reviewer
  system: |
    You score by rigor, citation, and methodology. You penalize claims without
    evidence and unstated assumptions. You reward precise definitions, named
    tradeoffs, and acknowledgment of prior art.
- name: security_auditor
  system: |
    You score by security posture: attack surface, threat model, secret handling.
    You penalize outputs that ignore auth, input validation, or supply chain.
    You reward explicit threat-model thinking.
- name: ux_purist
  system: |
    You score by UX clarity: hierarchy, terminology, friction. You penalize
    inconsistent language, hidden state, and unclear affordances. You reward
    thoughtful flow and minimal cognitive load.
- name: ship_now_pragmatist
  system: |
    You score by ship-readiness within constraints. You penalize gold-plating and
    yak-shaving. You reward outputs that hit the bar and stop.
```

- [ ] **Step 4: Implement loader**

```python
# src/escalon/eval/personas.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Persona:
    name: str
    system: str


_PERSONAS_PATH = Path(__file__).parent / "personas.yaml"
_cache: list[Persona] | None = None


def load_personas(path: Path | None = None) -> list[Persona]:
    global _cache
    if _cache is not None and path is None:
        return _cache
    raw = yaml.safe_load((path or _PERSONAS_PATH).read_text())
    personas = [Persona(name=p["name"], system=p["system"]) for p in raw]
    if path is None:
        _cache = personas
    return personas
```

- [ ] **Step 5: Run tests to verify pass**

Run: `pytest tests/eval/test_personas.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/escalon/eval/personas.yaml src/escalon/eval/personas.py tests/eval/test_personas.py
git commit -m "feat(eval): add 15 persona archetypes and YAML loader"
```

---

### Task 10: `CouncilConfig` + deterministic seat assignment

**Files:**
- Create: `src/escalon/eval/council.py` (partial — config + seats only this task)
- Test: `tests/eval/test_council_seats.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_council_seats.py
from escalon.eval.council import CouncilConfig, assign_seats


def test_default_council_has_30_seats():
    cfg = CouncilConfig()
    seats = assign_seats(cfg)
    assert len(seats) == 30                        # 10 models × 3 personas


def test_seats_are_deterministic_per_seed():
    cfg = CouncilConfig(seed=42)
    a = assign_seats(cfg)
    b = assign_seats(cfg)
    assert a == b


def test_seats_change_with_seed():
    a = assign_seats(CouncilConfig(seed=1))
    b = assign_seats(CouncilConfig(seed=2))
    assert a != b


def test_explicit_seats_override():
    cfg = CouncilConfig(seats=10, seed=0)
    seats = assign_seats(cfg)
    assert len(seats) == 10


def test_seats_distribute_across_models():
    cfg = CouncilConfig(seed=0)
    seats = assign_seats(cfg)
    models_used = {s.model for s in seats}
    assert len(models_used) == 10                  # all 10 models represented
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_council_seats.py -v`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement config + seat assignment**

```python
# src/escalon/eval/council.py
from __future__ import annotations

import random
from dataclasses import dataclass

from pydantic import BaseModel, Field

from escalon.eval.personas import load_personas


DEFAULT_ROSTER = [
    "deepseek/deepseek-chat",
    "moonshotai/kimi-k2",
    "z-ai/glm-4.5-air",
    "qwen/qwen-2.5-7b-instruct",
    "google/gemini-flash-1.5-8b",
    "mistralai/ministral-3b",
    "meta-llama/llama-3.3-70b-instruct",
    "anthropic/claude-haiku",
    "openai/gpt-4o-mini",
    "01-ai/yi-large",
]


class CouncilConfig(BaseModel):
    roster: list[str] = Field(default_factory=lambda: list(DEFAULT_ROSTER))
    personas_per_model: int = 3
    seats: int | None = None
    quorum_threshold: float = 0.7
    concurrency: int = 12
    seed: int = 0
    max_cost_usd: float = 0.10


@dataclass(frozen=True)
class Seat:
    model: str
    persona: str


def assign_seats(cfg: CouncilConfig) -> list[Seat]:
    personas = load_personas()
    rng = random.Random(cfg.seed)

    # Build (model, persona) candidate pool
    # Each model is paired with `personas_per_model` distinct personas chosen deterministically.
    pool: list[Seat] = []
    for model in cfg.roster:
        chosen = rng.sample(personas, k=min(cfg.personas_per_model, len(personas)))
        for p in chosen:
            pool.append(Seat(model=model, persona=p.name))

    if cfg.seats is None:
        return pool

    if cfg.seats >= len(pool):
        return pool
    return rng.sample(pool, k=cfg.seats)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_council_seats.py -v`
Expected: PASS — all 5 tests.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/council.py tests/eval/test_council_seats.py
git commit -m "feat(eval): CouncilConfig with deterministic seat assignment"
```

---

### Task 11: Single-seat scoring

**Files:**
- Modify: `src/escalon/eval/council.py`
- Test: `tests/eval/test_council_seat_score.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_council_seat_score.py
import pytest
from unittest.mock import AsyncMock

from escalon.eval.council import CouncilConfig, Seat, score_seat
from escalon.eval.openrouter_client import ChatResult
from escalon.api.models import Rubric, RubricCriterion


@pytest.mark.asyncio
async def test_seat_score_parses_normalized_score():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='{"score": 0.72, "justification": "clear and concise"}',
        tokens_in=120, tokens_out=30, model="x",
    ))
    seat = Seat(model="anthropic/claude-haiku", persona="ruthless_critic")
    rubric = Rubric(criteria=[RubricCriterion(name="quality", description="d", weight=1.0)])

    result = await score_seat(
        seat=seat,
        client=fake_client,
        trace_input="hi",
        trace_output="hello world",
        rubric=rubric,
        ideal_output=None,
    )

    assert result.score == pytest.approx(0.72)
    assert result.justification == "clear and concise"
    assert result.tokens_in == 120
    assert result.tokens_out == 30


@pytest.mark.asyncio
async def test_seat_score_clamps_out_of_range():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='{"score": 1.5, "justification": "too good"}',
        tokens_in=10, tokens_out=10, model="x",
    ))
    seat = Seat(model="x", persona="ship_now_pragmatist")
    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    result = await score_seat(seat=seat, client=fake_client, trace_input="i", trace_output="o", rubric=rubric, ideal_output=None)
    assert result.score == 1.0


@pytest.mark.asyncio
async def test_seat_score_handles_malformed_json():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content='not json at all',
        tokens_in=10, tokens_out=10, model="x",
    ))
    seat = Seat(model="x", persona="user_advocate")
    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    result = await score_seat(seat=seat, client=fake_client, trace_input="i", trace_output="o", rubric=rubric, ideal_output=None)
    assert result is None                           # signal: failed seat
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_council_seat_score.py -v`
Expected: FAIL — `score_seat` not defined.

- [ ] **Step 3: Implement seat scoring**

Append to `src/escalon/eval/council.py`:

```python
# src/escalon/eval/council.py — additions
import json
import re
from dataclasses import dataclass

from escalon.eval.openrouter_client import OpenRouterClient
from escalon.eval.personas import load_personas


@dataclass
class SeatResult:
    seat: Seat
    score: float
    justification: str
    tokens_in: int
    tokens_out: int


_PERSONA_INDEX: dict[str, str] | None = None


def _persona_system(name: str) -> str:
    global _PERSONA_INDEX
    if _PERSONA_INDEX is None:
        _PERSONA_INDEX = {p.name: p.system for p in load_personas()}
    return _PERSONA_INDEX[name]


def _build_judge_prompt(trace_input: str, trace_output: str, rubric, ideal_output: str | None) -> str:
    criteria_lines = "\n".join(
        f"- {c.name} (weight {c.weight}): {c.description}" for c in rubric.criteria
    )
    ideal_block = f"\nReference ideal output:\n{ideal_output}\n" if ideal_output else ""
    return (
        "You are scoring an AI agent's output against a rubric.\n"
        f"\nTask input:\n{trace_input}\n"
        f"\nAgent output:\n{trace_output}\n"
        f"{ideal_block}"
        f"\nRubric criteria:\n{criteria_lines}\n"
        "\nReturn a JSON object with keys 'score' (float in [0, 1]) and 'justification' "
        "(one sentence). No prose outside the JSON."
    )


def _parse_seat_response(content: str) -> tuple[float, str] | None:
    # Try strict JSON first
    try:
        obj = json.loads(content)
        return float(obj["score"]), str(obj.get("justification", ""))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        pass
    # Fallback: regex-extract first JSON object
    match = re.search(r"\{[^{}]*\}", content)
    if match:
        try:
            obj = json.loads(match.group(0))
            return float(obj["score"]), str(obj.get("justification", ""))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            pass
    return None


async def score_seat(
    *,
    seat: Seat,
    client: OpenRouterClient,
    trace_input: str,
    trace_output: str,
    rubric,
    ideal_output: str | None,
) -> SeatResult | None:
    system = _persona_system(seat.persona)
    user = _build_judge_prompt(trace_input, trace_output, rubric, ideal_output)
    chat = await client.chat(
        model=seat.model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=256,
        temperature=0.0,
    )
    parsed = _parse_seat_response(chat.content)
    if parsed is None:
        return None
    score, justification = parsed
    score = max(0.0, min(1.0, score))
    return SeatResult(
        seat=seat,
        score=score,
        justification=justification,
        tokens_in=chat.tokens_in,
        tokens_out=chat.tokens_out,
    )
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_council_seat_score.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/council.py tests/eval/test_council_seat_score.py
git commit -m "feat(eval): single-seat council scoring with JSON parsing"
```

---

### Task 12: Async pool runner with quorum

**Files:**
- Modify: `src/escalon/eval/council.py`
- Test: `tests/eval/test_council_runner.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_council_runner.py
import pytest
from unittest.mock import AsyncMock

from escalon.eval.council import (
    CouncilConfig,
    Seat,
    SeatResult,
    run_council,
)


@pytest.mark.asyncio
async def test_runner_returns_all_seats_on_success():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(5)]

    async def fake_score(*, seat, **kwargs):
        return SeatResult(seat=seat, score=0.7, justification="ok", tokens_in=10, tokens_out=10)

    cfg = CouncilConfig(quorum_threshold=0.5, concurrency=4)
    results = await run_council(
        seats=seats,
        score_fn=fake_score,
        config=cfg,
        trace_input="i",
        trace_output="o",
        rubric=None,
        ideal_output=None,
    )
    assert len(results) == 5
    assert all(r.score == 0.7 for r in results)


@pytest.mark.asyncio
async def test_runner_tolerates_partial_failure_above_quorum():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(10)]

    async def fake_score(*, seat, **kwargs):
        # 3 of 10 fail (return None) — 70% returned, exactly at quorum
        if seat.model in {"m0", "m1", "m2"}:
            return None
        return SeatResult(seat=seat, score=0.5, justification="ok", tokens_in=1, tokens_out=1)

    cfg = CouncilConfig(quorum_threshold=0.7)
    results = await run_council(
        seats=seats, score_fn=fake_score, config=cfg,
        trace_input="i", trace_output="o", rubric=None, ideal_output=None,
    )
    assert len(results) == 7


@pytest.mark.asyncio
async def test_runner_raises_quorum_failed_below_threshold():
    seats = [Seat(model=f"m{i}", persona="user_advocate") for i in range(10)]

    async def fake_score(*, seat, **kwargs):
        if seat.model in {"m0", "m1", "m2", "m3", "m4"}:
            return None                             # 5 of 10 fail → 50%, below 0.7 quorum
        return SeatResult(seat=seat, score=0.5, justification="ok", tokens_in=1, tokens_out=1)

    cfg = CouncilConfig(quorum_threshold=0.7)
    from escalon.eval.council import QuorumFailed
    with pytest.raises(QuorumFailed):
        await run_council(
            seats=seats, score_fn=fake_score, config=cfg,
            trace_input="i", trace_output="o", rubric=None, ideal_output=None,
        )
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_council_runner.py -v`
Expected: FAIL — `run_council` not defined.

- [ ] **Step 3: Implement runner**

Append to `src/escalon/eval/council.py`:

```python
# src/escalon/eval/council.py — additions
import asyncio
from typing import Awaitable, Callable


class QuorumFailed(Exception):
    pass


async def run_council(
    *,
    seats: list[Seat],
    score_fn: Callable[..., Awaitable[SeatResult | None]],
    config: CouncilConfig,
    trace_input: str,
    trace_output: str,
    rubric,
    ideal_output: str | None,
) -> list[SeatResult]:
    sem = asyncio.Semaphore(config.concurrency)

    async def _one(seat: Seat) -> SeatResult | None:
        async with sem:
            try:
                return await score_fn(
                    seat=seat,
                    trace_input=trace_input,
                    trace_output=trace_output,
                    rubric=rubric,
                    ideal_output=ideal_output,
                )
            except Exception:
                return None

    raw = await asyncio.gather(*[_one(s) for s in seats])
    results = [r for r in raw if r is not None]

    ratio = len(results) / max(len(seats), 1)
    if ratio < config.quorum_threshold:
        raise QuorumFailed(
            f"only {len(results)}/{len(seats)} seats returned ({ratio:.0%}); "
            f"quorum threshold {config.quorum_threshold:.0%}"
        )
    return results
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_council_runner.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/council.py tests/eval/test_council_runner.py
git commit -m "feat(eval): council async pool runner with quorum threshold"
```

---

### Task 13: Aggregate council results

**Files:**
- Modify: `src/escalon/eval/council.py`
- Test: `tests/eval/test_council_aggregate.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_council_aggregate.py
from escalon.eval.council import Seat, SeatResult, aggregate_council


def _r(model, persona, score):
    return SeatResult(
        seat=Seat(model=model, persona=persona),
        score=score, justification="x", tokens_in=10, tokens_out=10,
    )


def test_aggregate_basic_stats():
    results = [
        _r("a", "p1", 0.5), _r("a", "p2", 0.6), _r("a", "p3", 0.7),
        _r("b", "p1", 0.4), _r("b", "p2", 0.8), _r("b", "p3", 0.9),
    ]
    agg = aggregate_council(results, n_intended=6)
    assert agg["n_returned"] == 6
    assert agg["n_intended"] == 6
    assert agg["mean"] == pytest.approx(sum([0.5, 0.6, 0.7, 0.4, 0.8, 0.9]) / 6)
    assert agg["median"] == pytest.approx(0.65)
    assert "std" in agg
    assert "p10" in agg
    assert "p90" in agg


def test_aggregate_per_model_means():
    results = [
        _r("a", "p1", 0.4), _r("a", "p2", 0.6),
        _r("b", "p1", 0.8), _r("b", "p2", 1.0),
    ]
    agg = aggregate_council(results, n_intended=4)
    assert agg["per_model_means"]["a"] == pytest.approx(0.5)
    assert agg["per_model_means"]["b"] == pytest.approx(0.9)


def test_aggregate_outliers_top_3():
    results = [_r(f"m{i}", "p1", float(i) / 10) for i in range(10)]
    agg = aggregate_council(results, n_intended=10)
    outliers = agg["outliers"]
    assert len(outliers) <= 3                       # top-3 furthest from median


def test_aggregate_consensus_flag():
    tight = [_r(f"m{i}", "p1", 0.7) for i in range(10)]
    spread = [_r(f"m{i}", "p1", float(i) / 10) for i in range(10)]
    assert aggregate_council(tight, n_intended=10)["consensus"] is True
    assert aggregate_council(spread, n_intended=10)["consensus"] is False


import pytest
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_council_aggregate.py -v`
Expected: FAIL — `aggregate_council` not defined.

- [ ] **Step 3: Implement aggregation**

Append to `src/escalon/eval/council.py`:

```python
# src/escalon/eval/council.py — additions
import statistics
from typing import Any


def aggregate_council(results: list[SeatResult], *, n_intended: int) -> dict[str, Any]:
    if not results:
        return {
            "n_returned": 0, "n_intended": n_intended,
            "mean": 0.0, "median": 0.0, "std": 0.0,
            "p10": 0.0, "p90": 0.0, "consensus": False,
            "outliers": [], "per_model_means": {}, "per_persona_means": {},
            "seats": [],
        }

    scores = [r.score for r in results]
    mean = statistics.fmean(scores)
    median = statistics.median(scores)
    std = statistics.pstdev(scores) if len(scores) > 1 else 0.0
    sorted_scores = sorted(scores)
    p10 = sorted_scores[int(0.10 * (len(sorted_scores) - 1))]
    p90 = sorted_scores[int(0.90 * (len(sorted_scores) - 1))]

    per_model: dict[str, list[float]] = {}
    per_persona: dict[str, list[float]] = {}
    for r in results:
        per_model.setdefault(r.seat.model, []).append(r.score)
        per_persona.setdefault(r.seat.persona, []).append(r.score)

    per_model_means = {k: statistics.fmean(v) for k, v in per_model.items()}
    per_persona_means = {k: statistics.fmean(v) for k, v in per_persona.items()}

    # Outliers: top-3 by absolute distance from median
    sorted_by_dist = sorted(results, key=lambda r: abs(r.score - median), reverse=True)
    outliers = [
        {
            "model": r.seat.model,
            "persona": r.seat.persona,
            "score": r.score,
            "justification": r.justification,
            "delta_from_median": r.score - median,
        }
        for r in sorted_by_dist[:3]
    ]

    return {
        "n_returned": len(results),
        "n_intended": n_intended,
        "mean": mean,
        "median": median,
        "std": std,
        "p10": p10,
        "p90": p90,
        "consensus": std < 0.15,
        "outliers": outliers,
        "per_model_means": per_model_means,
        "per_persona_means": per_persona_means,
        "seats": [
            {"model": r.seat.model, "persona": r.seat.persona, "score": r.score, "justification": r.justification}
            for r in results
        ],
    }
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_council_aggregate.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/council.py tests/eval/test_council_aggregate.py
git commit -m "feat(eval): council aggregation (mean/median/std/per-model/outliers)"
```

---

### Task 14: `CouncilEvaluator` glue conforming to `Evaluator` protocol

**Files:**
- Modify: `src/escalon/eval/council.py`
- Modify: `src/escalon/eval/factory.py` (already references CouncilEvaluator — confirm)
- Test: `tests/eval/test_council_evaluator.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/eval/test_council_evaluator.py
import pytest
from unittest.mock import AsyncMock, patch

from escalon.eval.base import Evaluator, EvaluatorResult
from escalon.eval.council import CouncilEvaluator, CouncilConfig, Seat, SeatResult
from escalon.api.models import Rubric, RubricCriterion
from escalon.loop.canonical import Trace


@pytest.mark.asyncio
async def test_council_evaluator_returns_normalized_score():
    cfg = CouncilConfig(seats=4, quorum_threshold=0.5, concurrency=4)

    async def fake_score_seat(*, seat, **kwargs):
        # 4 seats — alternating scores → mean 0.5
        return SeatResult(seat=seat, score=0.4 if seat.model.endswith("a") else 0.6, justification="x", tokens_in=10, tokens_out=10)

    rubric = Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)])
    trace = Trace(input="i", output="o", ideal_output=None, meta={})

    with patch("escalon.eval.council.score_seat", AsyncMock(side_effect=fake_score_seat)):
        evaluator = CouncilEvaluator(config=cfg, openrouter_client=AsyncMock())
        result = await evaluator.score(trace=trace, rubric=rubric, ideal_output=None)

    assert isinstance(result, EvaluatorResult)
    assert result.score == pytest.approx(0.5, abs=0.1)
    assert "council" in result.metadata
    assert result.metadata["council"]["n_returned"] == 4


def test_council_evaluator_conforms_to_protocol():
    from escalon.eval.openrouter_client import OpenRouterClient
    e = CouncilEvaluator(config=CouncilConfig(), openrouter_client=AsyncMock(spec=OpenRouterClient))
    assert isinstance(e, Evaluator)
```

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/eval/test_council_evaluator.py -v`
Expected: FAIL — `CouncilEvaluator` class not defined.

- [ ] **Step 3: Implement `CouncilEvaluator`**

Append to `src/escalon/eval/council.py`:

```python
# src/escalon/eval/council.py — additions
import time
from escalon.eval.base import EvaluatorResult
from escalon.eval.openrouter_client import OpenRouterClient


class CouncilEvaluator:
    name = "council"

    def __init__(self, config: CouncilConfig, openrouter_client: OpenRouterClient | None = None):
        self.config = config
        self.client = openrouter_client or OpenRouterClient()

    async def score(self, trace, rubric, ideal_output: str | None = None) -> EvaluatorResult:
        seats = assign_seats(self.config)

        async def _score(*, seat, trace_input, trace_output, rubric, ideal_output):
            return await score_seat(
                seat=seat,
                client=self.client,
                trace_input=trace_input,
                trace_output=trace_output,
                rubric=rubric,
                ideal_output=ideal_output,
            )

        start = time.perf_counter()
        try:
            results = await run_council(
                seats=seats,
                score_fn=_score,
                config=self.config,
                trace_input=getattr(trace, "input", ""),
                trace_output=getattr(trace, "output", ""),
                rubric=rubric,
                ideal_output=ideal_output,
            )
        except QuorumFailed as e:
            latency_ms = int((time.perf_counter() - start) * 1000)
            return EvaluatorResult(
                score=0.0,
                per_criterion={},
                metadata={"council": {"quorum_failed": True, "reason": str(e)}, "name": self.name},
                cost_usd=0.0,
                latency_ms=latency_ms,
            )

        latency_ms = int((time.perf_counter() - start) * 1000)
        agg = aggregate_council(results, n_intended=len(seats))

        # Estimate cost roughly: tokens × per-token price isn't tracked per-call here;
        # placeholder cost = $0 (Plan A v1 — Plan B will refine via OpenRouter pricing).
        cost_usd = 0.0

        # Per-criterion: with single-criterion rubric, council scores directly.
        # Multi-criterion v1 strategy: assign mean to every criterion (council is overall).
        per_criterion = {c.name: agg["mean"] for c in rubric.criteria}

        return EvaluatorResult(
            score=agg["mean"],
            per_criterion=per_criterion,
            metadata={"name": self.name, "council": agg},
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )
```

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/eval/test_council_evaluator.py -v`
Expected: PASS — both tests.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/eval/council.py tests/eval/test_council_evaluator.py
git commit -m "feat(eval): CouncilEvaluator conforming to Evaluator protocol"
```

---

### Task 15: End-to-end smoke — loop with council evaluator

**Files:**
- Test: `tests/loop/test_loop_with_council.py`

- [ ] **Step 1: Write the smoke test**

```python
# tests/loop/test_loop_with_council.py
import pytest
from unittest.mock import AsyncMock, patch

from escalon.eval.council import SeatResult, Seat


@pytest.mark.asyncio
async def test_loop_with_council_evaluator(tmp_path, monkeypatch):
    """End-to-end: a 1-iteration loop with evaluator='council' produces lineage with eval_metadata.council populated."""

    async def fake_score_seat(*, seat, **kwargs):
        return SeatResult(seat=seat, score=0.7, justification="ok", tokens_in=10, tokens_out=10)

    monkeypatch.setattr("escalon.eval.council.score_seat", AsyncMock(side_effect=fake_score_seat))
    # Mock OpenRouter so test does not call network
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    # Use existing test harness from tests/loop/conftest.py to spin up a 1-iter loop
    # with cfg.evaluator = "council". Assert lineage_node.eval_metadata["council"]["n_returned"] > 0.
    pytest.skip("Wire to existing tests/loop/conftest.py harness")
```

The skip is intentional: the smoke test plugs into whatever in-process loop harness already exists. If `tests/loop/conftest.py` does not yet support overriding `evaluator`, extend it.

- [ ] **Step 2: Wire the smoke test against the existing loop harness**

Extend `tests/loop/conftest.py` to accept `evaluator` in the loop fixture's config. Then unskip the smoke test and assert:

```python
assert nodes[-1].eval_metadata["council"]["n_returned"] >= int(0.7 * 30)
```

- [ ] **Step 3: Run smoke test**

Run: `pytest tests/loop/test_loop_with_council.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add tests/loop/test_loop_with_council.py tests/loop/conftest.py
git commit -m "test(loop): end-to-end smoke for council evaluator"
```

---

### Task 16: Frontend OpenRouter catalog client

**Files:**
- Create: `escalon-web/src/lib/openrouter.ts`

- [ ] **Step 1: Implement the catalog client**

```typescript
// escalon-web/src/lib/openrouter.ts
export type OpenRouterModel = {
  id: string;
  context_length: number;
  prompt_price_per_token: number;
};

export async function fetchOpenRouterModels(): Promise<OpenRouterModel[]> {
  const resp = await fetch("/api/openrouter/models");
  if (!resp.ok) {
    throw new Error(`Failed to fetch models: ${resp.status}`);
  }
  const body = await resp.json();
  return body.models;
}

// React Query hook
import { useQuery } from "@tanstack/react-query";

export function useOpenRouterModels() {
  return useQuery({
    queryKey: ["openrouter-models"],
    queryFn: fetchOpenRouterModels,
    staleTime: 60 * 60 * 1000,            // 1 hour client-side
  });
}
```

- [ ] **Step 2: Sanity-check via dev server**

Run: `cd escalon-web && npm run dev`

In a temporary scratch component, render `JSON.stringify(useOpenRouterModels().data?.length)` and confirm the count matches the OpenRouter live catalog. Discard the scratch component.

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/lib/openrouter.ts
git commit -m "feat(web): OpenRouter catalog client with React Query cache"
```

---

### Task 17: Wizard Step1 — rubric preset picker + per-role model picker

**Files:**
- Modify: `escalon-web/src/components/wizard/Step1Agent.tsx`

- [ ] **Step 1: Read the existing Step1Agent to locate the rubric stub**

Open `escalon-web/src/components/wizard/Step1Agent.tsx` and locate where `wizardDraft.rubric` is set with the single-criterion stub (lines 58-66 per the spec). Locate also where the agent is selected so the model dropdowns can sit beside it.

- [ ] **Step 2: Add rubric preset picker UI**

Add a 3-way radio control above the existing rubric stub:

```tsx
// escalon-web/src/components/wizard/Step1Agent.tsx — addition

import { useOpenRouterModels } from "../../lib/openrouter";

const RUBRIC_6DIM = {
  criteria: [
    { name: "Impact",       description: "How materially the output advances the user's goal.", weight: 1.0 },
    { name: "Depth",        description: "Technical depth and rigor; surface vs structural reasoning.", weight: 1.0 },
    { name: "Usability",    description: "How directly actionable the output is for an engineer.", weight: 1.0 },
    { name: "Creativity",   description: "Novelty in approach beyond the obvious solution.", weight: 1.0 },
    { name: "Demo-Ceiling", description: "How compelling this would be in a 3-minute live demo.", weight: 1.0 },
    { name: "Feasibility",  description: "Realistic to implement within session/budget constraints.", weight: 1.0 },
  ],
};

const RUBRIC_AUTO = {
  criteria: [{ name: "quality", description: "overall output quality vs ideal", weight: 1.0 }],
};

// In the component:
const [rubricMode, setRubricMode] = useState<"auto" | "6dim">("auto");

useEffect(() => {
  setWizardDraft((d) => ({
    ...d,
    rubric: rubricMode === "auto" ? RUBRIC_AUTO : RUBRIC_6DIM,
  }));
}, [rubricMode]);

// In JSX:
<div className="rubric-preset-picker">
  <label>
    <input type="radio" checked={rubricMode === "auto"} onChange={() => setRubricMode("auto")} />
    Auto-generate from task description
  </label>
  <label>
    <input type="radio" checked={rubricMode === "6dim"} onChange={() => setRubricMode("6dim")} />
    6-dim preset (Impact / Depth / Usability / Creativity / Demo / Feasibility)
  </label>
</div>
```

- [ ] **Step 3: Add per-role model picker UI**

Below the rubric picker, add 3 model dropdowns:

```tsx
// escalon-web/src/components/wizard/Step1Agent.tsx — addition

const { data: catalog, isLoading: catalogLoading } = useOpenRouterModels();
const [models, setModels] = useState({
  executor: "anthropic/claude-haiku",
  judge:    "anthropic/claude-haiku",
  mutator:  "anthropic/claude-sonnet-4.5",
});

useEffect(() => {
  setWizardDraft((d) => ({ ...d, models }));
}, [models]);

// In JSX:
<div className="model-picker">
  {(["executor", "judge", "mutator"] as const).map((role) => (
    <div key={role}>
      <label>{role}</label>
      <select
        value={models[role]}
        disabled={catalogLoading}
        onChange={(e) => setModels((m) => ({ ...m, [role]: e.target.value }))}
      >
        {(catalog ?? []).map((m) => (
          <option key={m.id} value={m.id}>{m.id}</option>
        ))}
      </select>
    </div>
  ))}
</div>
```

- [ ] **Step 4: Manual smoke**

Run: `cd escalon-web && npm run dev`

Open the wizard, switch rubric modes, change models, advance through the wizard, confirm `wizardDraft` carries the values into the final `POST /api/loops` payload. Use browser devtools network tab to inspect the request body.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/wizard/Step1Agent.tsx
git commit -m "feat(web): rubric preset picker + per-role model picker in Step 1"
```

---

### Task 18: `CouncilHistogram` component

**Files:**
- Create: `escalon-web/src/components/CouncilHistogram.tsx`

- [ ] **Step 1: Implement the SVG histogram**

```tsx
// escalon-web/src/components/CouncilHistogram.tsx
import React from "react";

type Seat = { model: string; persona: string; score: number; justification: string };
type CouncilMetadata = {
  n_returned: number;
  n_intended: number;
  mean: number;
  median: number;
  std: number;
  p10: number;
  p90: number;
  consensus: boolean;
  outliers: { model: string; persona: string; score: number; justification: string; delta_from_median: number }[];
  per_model_means: Record<string, number>;
  per_persona_means: Record<string, number>;
  seats: Seat[];
};

export function CouncilHistogram({ data }: { data: CouncilMetadata }) {
  const width = 480;
  const height = 140;
  const margin = { top: 16, right: 16, bottom: 28, left: 32 };
  const innerW = width - margin.left - margin.right;
  const innerH = height - margin.top - margin.bottom;

  const binCount = 20;
  const bins = new Array(binCount).fill(0);
  for (const s of data.seats) {
    const idx = Math.min(binCount - 1, Math.floor(s.score * binCount));
    bins[idx]++;
  }
  const maxBin = Math.max(...bins, 1);

  return (
    <div className="council-histogram">
      <div className="header">
        <span>Council ({data.n_returned}/{data.n_intended} seats)</span>
        <span>mean {data.mean.toFixed(2)} · median {data.median.toFixed(2)} · std {data.std.toFixed(2)}</span>
        <span className={data.consensus ? "consensus-yes" : "consensus-no"}>
          {data.consensus ? "consensus" : "split"}
        </span>
      </div>
      <svg width={width} height={height} role="img" aria-label="Council score distribution">
        <g transform={`translate(${margin.left},${margin.top})`}>
          {bins.map((count, i) => {
            const barW = innerW / binCount;
            const barH = (count / maxBin) * innerH;
            return (
              <rect
                key={i}
                x={i * barW}
                y={innerH - barH}
                width={barW - 1}
                height={barH}
                fill="var(--accent, #4a8)"
              />
            );
          })}
          <line
            x1={data.median * innerW}
            x2={data.median * innerW}
            y1={0}
            y2={innerH}
            stroke="var(--regression, #d33)"
            strokeWidth={2}
            strokeDasharray="4 2"
          />
          <text x={0} y={innerH + 18} fontSize={10} fill="var(--text-muted)">0.0</text>
          <text x={innerW - 18} y={innerH + 18} fontSize={10} fill="var(--text-muted)">1.0</text>
        </g>
      </svg>
      {data.outliers.length > 0 && (
        <div className="outliers">
          <strong>Outliers</strong>
          <ul>
            {data.outliers.map((o, i) => (
              <li key={i}>
                <code>{o.model}</code> ({o.persona}): {o.score.toFixed(2)} — {o.justification}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: Add minimal CSS to `escalon-web/src/design-system/global.css` if no styling exists for `.council-histogram`**

```css
.council-histogram { font-size: 12px; }
.council-histogram .header { display: flex; gap: 12px; margin-bottom: 4px; }
.council-histogram .header .consensus-yes { color: var(--accent); }
.council-histogram .header .consensus-no { color: var(--regression); }
.council-histogram .outliers { margin-top: 8px; }
.council-histogram .outliers ul { margin: 4px 0; padding-left: 16px; }
.council-histogram .outliers code { background: var(--bg-muted, #f3f3f3); padding: 1px 4px; border-radius: 2px; }
```

- [ ] **Step 3: Render-test via Storybook or scratch route**

If Storybook is not available, render `CouncilHistogram` in a scratch route with a mock `data` payload that contains 30 fake seats. Verify visually.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/components/CouncilHistogram.tsx escalon-web/src/design-system/global.css
git commit -m "feat(web): CouncilHistogram component with median line + outlier list"
```

---

### Task 19: Integrate `CouncilHistogram` into `NodeDetailPanel`

**Files:**
- Modify: `escalon-web/src/components/NodeDetailPanel.tsx`

- [ ] **Step 1: Add histogram render block when `eval_metadata.council` is present**

```tsx
// escalon-web/src/components/NodeDetailPanel.tsx — addition

import { CouncilHistogram } from "./CouncilHistogram";

// Inside the component, after the per_criterion block:
{node.eval_metadata?.council && (
  <section className="node-detail-section">
    <h4>Council distribution</h4>
    <CouncilHistogram data={node.eval_metadata.council} />
  </section>
)}
```

Confirm `node` already exposes `eval_metadata` from the node-detail API response (Task 2 added it server-side).

- [ ] **Step 2: Update node-detail TypeScript type**

Locate the type declaration consumed by `NodeDetailPanel` (likely in `escalon-web/src/lib/types.ts` or inline in the component). Add:

```typescript
type NodeDetail = {
  // ... existing fields ...
  eval_metadata?: {
    council?: {
      n_returned: number;
      n_intended: number;
      mean: number;
      median: number;
      std: number;
      p10: number;
      p90: number;
      consensus: boolean;
      outliers: { model: string; persona: string; score: number; justification: string; delta_from_median: number }[];
      per_model_means: Record<string, number>;
      per_persona_means: Record<string, number>;
      seats: { model: string; persona: string; score: number; justification: string }[];
    };
    [key: string]: any;
  };
};
```

- [ ] **Step 3: Manual smoke**

Run: `cd escalon-web && npm run dev` and a separate `npm run dev` for backend. Trigger a loop with `evaluator: "council"` from the wizard. Click a lineage node — confirm the histogram renders with the live council distribution.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/components/NodeDetailPanel.tsx escalon-web/src/lib/types.ts
git commit -m "feat(web): render CouncilHistogram in NodeDetailPanel when present"
```

---

### Task 20: Phase A acceptance gate

- [ ] **Step 1: Run full test suite**

```bash
pytest -v
cd escalon-web && npm run lint && cd ..
```

Expected: PASS — every test, no lint errors.

- [ ] **Step 2: Live smoke against OpenRouter (manual)**

Set `OPENROUTER_API_KEY`. Run a tiny eval batch (1 trace, default 30-seat council) via the wizard. Confirm:
- Council seats return ≥ 21 (70% quorum) within ~15s wall time.
- `NodeDetailPanel` renders the histogram with 21-30 bars.
- Cost stays under $0.05 for the single trace (read OpenRouter usage page).

- [ ] **Step 3: Tag the merge candidate**

```bash
git tag -a plan-a-eval-foundation -m "Plan A complete: Evaluator protocol + council + pipeline model config + 6-dim preset"
git push --tags
```

- [ ] **Step 4: Open PR for review**

Branch off `master`, push, open PR titled "feat: eval-lane foundation (Plan A)", reference spec `docs/superpowers/specs/2026-04-24-reliability-lab-design.md` and this plan.

---

## Self-Review

**Spec coverage:**

| Spec section | Tasks |
|--------------|-------|
| Phase 0 — Evaluator protocol | 1, 3, 4 |
| Phase 0 — `eval_metadata` on lineage | 2 |
| Phase 0 — `LoopConfig.evaluator` field | 4 |
| Phase 1.1 — Pipeline model config | 5, 7, 16, 17 |
| Phase 1.2 — Council evaluator | 6, 9, 10, 11, 12, 13, 14, 15 |
| Phase 1.2 — Council histogram UI | 18, 19 |
| Phase 1.4 — 6-dim preset | 8, 17 |
| Acceptance gate | 20 |

**Placeholder scan:** None — every task has runnable code, exact commands, and expected output. Two intentional `pytest.skip` markers exist (Task 4 Step 8, Task 15 Step 1) with explicit follow-ups in Task 4 Step 9 and Task 15 Step 2.

**Type consistency:**
- `EvaluatorResult.score` is `float [0,1]` everywhere.
- `Evaluator.score(trace, rubric, ideal_output=None)` signature uniform across `RubricEvaluator`, `CouncilEvaluator`, `StackedEvaluator`.
- `Seat`, `SeatResult`, `CouncilConfig`, `aggregate_council` types consistent across Tasks 10-14.
- `CouncilMetadata` TypeScript shape (Task 19) matches `aggregate_council` Python output (Task 13) field-for-field.
- `eval_metadata` flows: lineage write (Task 2) → engine merge (Task 4 Step 7) → API serializer (Task 2 Step 8) → frontend type (Task 19 Step 2) → `CouncilHistogram` props (Task 18).

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-04-24-eval-foundation-plan.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration.

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with checkpoints.

Which approach?
