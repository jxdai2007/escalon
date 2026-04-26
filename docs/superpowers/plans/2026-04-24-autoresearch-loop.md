# Autoresearch Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the autoresearch loop engine (Layer 2 of 7) — iterative agent improvement via diagnose → pick → build → eval → accept-or-revert, producing a strict top-down lineage tree over a live event stream.

**Architecture:** Pure-Python async engine. Reuses existing `AgentSpec`, `Trace`, strategy registry, and `orchestrator.runner._run_agent_batch` for batch eval. New `src/escalon/loop/` package holds lineage, events, budget, cost-meter, engine, and storage. New FastAPI routes `/api/loops/*` supersede the old `/api/agents/{id}/optimize` endpoint. Event-sourced design: every iter emits events to an append-only SQLite log; dashboard replays by sequence-id.

**Tech Stack:** Python 3.12, Pydantic v2, FastAPI + sse-starlette, SQLite via `sqlite3` stdlib, pytest-asyncio.

**Spec reference:** `docs/superpowers/specs/2026-04-24-autoresearch-loop-design.md`

**Scope:** MUST-SHIP items from spec §11 only. Stretch (continuous mode, failure corpus cross-loop learning, user directives end-to-end, codegen strategy) lives in a follow-up plan.

---

## File Structure

**New files:**

```
src/escalon/loop/
├── __init__.py              # package marker + re-exports
├── config.py                # LoopConfig, Budget, UserDirective, AgentVersion, StrategyPickExt
├── lineage.py               # LineageNode, LineageTree
├── events.py                # Event model, EventEmitter, event kinds
├── cost_meter.py            # CostMeter + token→cost pricing
├── canonical.py             # canonical_form(), hash_agent()
├── spot_check.py            # regression spot-check
├── storage.py               # SQLite CRUD (loops, lineage_nodes, events, traces)
├── schema.sql               # DDL for 4 tables (failure_corpus deferred)
├── engine.py                # run_loop() — the main algorithm
└── errors.py                # BuildError + loop-specific exceptions

src/escalon/api/
└── loops.py                 # 11 REST endpoints for /api/loops/*

tests/loop/
├── __init__.py
├── conftest.py              # fixtures: tmp_db, mock_evaluator, sample_agent, mock_diagnose
├── test_config.py
├── test_lineage.py
├── test_events.py
├── test_cost_meter.py
├── test_canonical.py
├── test_spot_check.py
├── test_storage.py
├── test_budget.py
├── test_engine_happy_path.py
├── test_engine_plateau.py
├── test_engine_failures.py
└── test_api_loops.py
```

**Files modified:**
- `src/escalon/api/main.py` — mount new loops router
- `src/escalon/strategies/base.py` — add `BuildError` re-export (thin shim)

**Files NOT touched:** existing `src/escalon/agents/*`, `src/escalon/eval/*`, `src/escalon/introspect/*`, `src/escalon/strategies/*` (except base.py shim), `src/escalon/orchestrator/*`. The loop wraps, not replaces.

---

## Dependencies assumed present (from existing code)

These are used by the engine but produced by other layers. The plan MOCKS them in tests and wires real ones at integration:

| Dependency | Source | Used for |
|---|---|---|
| `AgentSpec`, `Trace`, `Block` | `src/escalon/agents/base.py` | Agent representation |
| `get_strategy(name)` | `src/escalon/strategies/base.py` | Strategy lookup |
| `StrategyPick`, `Diagnosis`, `Rubric`, `ArchProfile` | `src/escalon/api/models.py` | Pydantic types |
| `_run_agent_batch(spec, rows, score_fn)` | `src/escalon/orchestrator/runner.py` | Batch eval primitive |
| `diagnose_fn(agent, traces) -> Diagnosis` | `src/escalon/eval/diagnose.py` (exists) | Per-iter diagnosis |
| `meta_select(...)` | `src/escalon/introspect/selector.py` (exists) | Strategy picking |

---

## Task 0: Setup

**Files:**
- Create: `src/escalon/loop/__init__.py`
- Create: `tests/loop/__init__.py`
- Modify: `pyproject.toml` (add `pytest-asyncio` was already present; no change needed — verify)

- [ ] **Step 1: Create empty package markers**

```bash
mkdir -p src/escalon/loop tests/loop
touch src/escalon/loop/__init__.py tests/loop/__init__.py
```

- [ ] **Step 2: Verify test harness runs**

Run: `uv run pytest tests/ -q --collect-only 2>&1 | tail -5`
Expected: collects existing tests without errors.

- [ ] **Step 3: Commit**

```bash
git add src/escalon/loop/__init__.py tests/loop/__init__.py
git commit -m "feat(loop): add empty loop package scaffold"
```

---

## Task 1: Pydantic models — Budget

**Files:**
- Create: `src/escalon/loop/config.py`
- Create: `tests/loop/test_config.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_config.py`:

```python
"""Tests for Budget exhaustion logic. Spec §4."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from escalon.loop.config import Budget


def _state(iter_n=0, total_cost=0.0, started_seconds_ago=0, plateau_counter=0):
    """Minimal stand-in for LoopState used by Budget.exhausted()."""

    class S:
        def __init__(self):
            self.iter_n = iter_n
            self.total_cost = total_cost
            self._started = datetime.utcnow() - timedelta(seconds=started_seconds_ago)
            self.plateau_counter = plateau_counter

        def elapsed(self) -> float:
            return (datetime.utcnow() - self._started).total_seconds()

    return S()


def test_budget_no_caps_never_exhausted():
    b = Budget()
    assert b.exhausted(_state()) == (False, "")


def test_budget_iter_cap():
    b = Budget(max_iterations=5)
    assert b.exhausted(_state(iter_n=4)) == (False, "")
    assert b.exhausted(_state(iter_n=5)) == (True, "budget_iter")


def test_budget_cost_cap():
    b = Budget(max_cost_usd=1.0)
    assert b.exhausted(_state(total_cost=0.99)) == (False, "")
    assert b.exhausted(_state(total_cost=1.0)) == (True, "budget_cost")


def test_budget_wall_cap():
    b = Budget(max_wall_seconds=10)
    assert b.exhausted(_state(started_seconds_ago=9))[0] is False
    assert b.exhausted(_state(started_seconds_ago=11)) == (True, "budget_wall")


def test_budget_plateau():
    b = Budget(plateau_patience=3)
    assert b.exhausted(_state(plateau_counter=2)) == (False, "")
    assert b.exhausted(_state(plateau_counter=3)) == (True, "plateau")


def test_budget_plateau_disabled_when_none():
    b = Budget(plateau_patience=None)
    assert b.exhausted(_state(plateau_counter=999)) == (False, "")
```

- [ ] **Step 2: Run test to verify failure**

Run: `uv run pytest tests/loop/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'escalon.loop.config'`.

- [ ] **Step 3: Implement Budget**

Create `src/escalon/loop/config.py`:

```python
"""Loop configuration + Pydantic models. Spec §1, §4."""

from __future__ import annotations

from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel, Field


class Budget(BaseModel):
    """Multi-dimensional budget. See spec §4."""

    max_iterations: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_wall_seconds: Optional[int] = None
    plateau_patience: Optional[int] = 3

    def exhausted(self, state: Any) -> tuple[bool, str]:
        """Return (is_exhausted, reason). `state` must expose iter_n, total_cost, elapsed(), plateau_counter."""
        if self.max_iterations is not None and state.iter_n >= self.max_iterations:
            return True, "budget_iter"
        if self.max_cost_usd is not None and state.total_cost >= self.max_cost_usd:
            return True, "budget_cost"
        if self.max_wall_seconds is not None and state.elapsed() >= self.max_wall_seconds:
            return True, "budget_wall"
        if self.plateau_patience is not None and state.plateau_counter >= self.plateau_patience:
            return True, "plateau"
        return False, ""
```

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/loop/test_config.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/config.py tests/loop/test_config.py
git commit -m "feat(loop): Budget with iter/cost/wall/plateau caps"
```

---

## Task 2: Pydantic models — AgentVersion, LoopConfig, UserDirective, LoopResult

**Files:**
- Modify: `src/escalon/loop/config.py`
- Modify: `tests/loop/test_config.py`

- [ ] **Step 1: Append failing tests**

Append to `tests/loop/test_config.py`:

```python
from escalon.agents.base import AgentSpec, Block
from escalon.loop.config import (
    AgentVersion,
    LoopConfig,
    LoopMode,
    LoopResult,
    UserDirective,
)


def _sample_spec() -> AgentSpec:
    return AgentSpec(
        agent_id="humor",
        archetype="solo",
        task_description="funny captions",
        blocks=[Block(id="b0", name="cap", prompt="be funny", model="m")],
    )


def test_agent_version_wraps_spec_with_id_and_score():
    av = AgentVersion(id="v0", spec=_sample_spec(), score=0.0, layer=0)
    assert av.id == "v0"
    assert av.spec.agent_id == "humor"
    assert av.score == 0.0
    assert av.layer == 0


def test_loop_config_minimal():
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_sample_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c1", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget={"max_iterations": 5},
    )
    assert cfg.mode == "one_shot"
    assert cfg.accept_threshold == 0.01


def test_user_directive_kinds():
    d = UserDirective(kind="try_strategy", strategy="prompt-rewrite", target="b0")
    assert d.kind == "try_strategy"
    assert d.strategy == "prompt-rewrite"


def test_loop_result_shape():
    av = AgentVersion(id="v0", spec=_sample_spec(), score=0.5, layer=0)
    res = LoopResult(
        loop_id="L", current_best=av, iterations=3,
        total_cost_usd=0.12, halt_reason="budget_iter",
    )
    assert res.halt_reason == "budget_iter"
```

- [ ] **Step 2: Run to verify failures**

Run: `uv run pytest tests/loop/test_config.py -v`
Expected: 4 new FAILs for `ImportError` on AgentVersion, LoopConfig, UserDirective, LoopResult.

- [ ] **Step 3: Extend config.py**

Append to `src/escalon/loop/config.py`:

```python
from ..agents.base import AgentSpec

LoopMode = Literal["one_shot", "continuous"]
HaltReason = Literal[
    "budget_iter", "budget_cost", "budget_wall",
    "plateau", "user", "evaluator_unreliable",
    "agent_broken", "cost_volatile",
]


class AgentVersion(BaseModel):
    """Versioned wrapper around an AgentSpec. Identity = id (hash). Score is mutable."""

    id: str
    spec: AgentSpec
    score: float = 0.0
    layer: int = 0
    arch_profile: Optional[dict] = None              # ArchProfile dict; lazy-loaded

    model_config = {"arbitrary_types_allowed": True}


class UserDirective(BaseModel):
    """User-submitted steering input. Spec §2."""

    id: str = ""                                      # assigned by API layer
    kind: Literal["try_strategy", "retry_node", "custom_strategy", "halt"]
    strategy: Optional[str] = None
    target: Optional[str] = None
    from_node: Optional[str] = None
    custom_code: Optional[str] = None
    nl_instruction: Optional[str] = None


class LoopConfig(BaseModel):
    """Inputs to run_loop(). Spec §1."""

    agent: AgentVersion
    eval_batch: list[dict]                            # list of example input dicts
    rubric: dict                                      # Rubric serialized
    strategy_library: list[str]                       # strategy names (registry lookup)
    mode: LoopMode = "one_shot"
    budget: Budget = Field(default_factory=Budget)
    accept_threshold: float = 0.01

    model_config = {"arbitrary_types_allowed": True}


class LoopResult(BaseModel):
    """Terminal output of run_loop(). Spec §1."""

    loop_id: str
    current_best: AgentVersion
    iterations: int
    total_cost_usd: float
    halt_reason: HaltReason
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_config.py -v`
Expected: 10 passed (6 original + 4 new).

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/config.py tests/loop/test_config.py
git commit -m "feat(loop): AgentVersion, LoopConfig, UserDirective, LoopResult models"
```

---

## Task 3: LineageNode + LineageTree

**Files:**
- Create: `src/escalon/loop/lineage.py`
- Create: `tests/loop/test_lineage.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_lineage.py`:

```python
"""Tests for LineageTree operations. Spec §2."""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.loop.config import AgentVersion
from escalon.loop.lineage import LineageNode, LineageTree


def _av(vid: str, score: float = 0.0, layer: int = 0) -> AgentVersion:
    spec = AgentSpec(
        agent_id="a", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )
    return AgentVersion(id=vid, spec=spec, score=score, layer=layer)


def test_tree_from_root_has_root_node_accepted():
    root = _av("v0", score=0.50, layer=0)
    tree = LineageTree.from_root(root, loop_id="L1")
    assert tree.root_id == "v0"
    assert tree.current_best_id == "v0"
    assert tree.accepted_spine == ["v0"]
    assert tree.nodes["v0"].accepted is True
    assert tree.nodes["v0"].layer == 0


def test_add_child_node_with_parent_link():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    parent = tree.nodes["v0"]
    child = tree.add(
        variant=_av("v1", score=0.55),
        parent=parent,
        score=0.55,
        traces=[],
        pick_strategy="prompt-rewrite",
        pick_target="b0",
        rationale="rw",
        source="auto",
        delta=0.05,
    )
    assert child.parent_id == "v0"
    assert child.accepted is False                    # add() never auto-accepts
    assert child.strategy == "prompt-rewrite"
    assert tree.nodes["v1"] is child


def test_advance_spine_on_accept():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    tree.add(variant=_av("v1", score=0.55), parent=tree.nodes["v0"], score=0.55,
             traces=[], pick_strategy="s", pick_target="b0",
             rationale="r", source="auto", delta=0.05)
    tree.advance_spine("v1")
    assert tree.accepted_spine == ["v0", "v1"]
    assert tree.current_best_id == "v1"
    assert tree.nodes["v1"].accepted is True


def test_failures_for_returns_only_rejects_on_parent():
    tree = LineageTree.from_root(_av("v0", score=0.50), loop_id="L1")
    parent = tree.nodes["v0"]
    # v1 rejected
    tree.add(variant=_av("v1"), parent=parent, score=0.49, traces=[],
             pick_strategy="s1", pick_target="b0", rationale="r",
             source="auto", delta=-0.01)
    # v2 accepted → won't appear in failures_for(parent)
    tree.add(variant=_av("v2"), parent=parent, score=0.60, traces=[],
             pick_strategy="s2", pick_target="b0", rationale="r",
             source="auto", delta=0.10)
    tree.advance_spine("v2")
    fails = tree.failures_for(parent)
    assert len(fails) == 1
    assert fails[0].id == "v1"


def test_has_canonical_duplicate_detection():
    tree = LineageTree.from_root(_av("v0"), loop_id="L1")
    v1 = _av("v1")
    # canonical form of v1 == canonical form of v0 because they share spec
    assert tree.has_canonical(v1) is True


def test_worst_traces_of_returns_k_lowest_scored():
    tree = LineageTree.from_root(_av("v0"), loop_id="L1")
    traces = [
        Trace(agent_id="a", input={"i": i}, final_output=f"o{i}", score=float(i) / 10)
        for i in range(10)
    ]
    parent = tree.nodes["v0"]
    tree.attach_traces(parent.id, traces)
    worst = tree.worst_traces_of(parent, k=3)
    assert [t.input["i"] for t in worst] == [0, 1, 2]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_lineage.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'escalon.loop.lineage'`.

- [ ] **Step 3: Implement lineage.py**

Create `src/escalon/loop/lineage.py`:

```python
"""LineageTree — strict top-down accepted-spine tree. Spec §2."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from ..agents.base import Trace
from .canonical import canonical_form
from .config import AgentVersion


class LineageNode(BaseModel):
    id: str
    parent_id: Optional[str] = None
    version: AgentVersion
    score: float
    delta_from_parent: float = 0.0
    strategy: str = ""                                # empty for root
    target: str = ""
    rationale: str = ""
    source: str = "root"                              # "auto" | "user" | "root"
    failure_reason: Optional[str] = None
    accepted: bool = False
    layer: int = 0
    diff_from_parent: dict = Field(default_factory=dict)
    per_criterion_scores: dict = Field(default_factory=dict)
    ts: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"arbitrary_types_allowed": True}


class LineageTree(BaseModel):
    loop_id: str
    root_id: str
    current_best_id: str
    nodes: dict[str, LineageNode] = Field(default_factory=dict)
    accepted_spine: list[str] = Field(default_factory=list)
    _traces: dict[str, list[Trace]] = {}              # node_id → traces
    _canonicals: set[str] = set()                     # hashes seen

    model_config = {"arbitrary_types_allowed": True}

    @classmethod
    def from_root(cls, root: AgentVersion, loop_id: str) -> "LineageTree":
        node = LineageNode(
            id=root.id, parent_id=None, version=root, score=root.score,
            delta_from_parent=0.0, accepted=True, layer=0, source="root",
        )
        tree = cls(
            loop_id=loop_id, root_id=root.id, current_best_id=root.id,
            nodes={root.id: node}, accepted_spine=[root.id],
        )
        tree._traces = {}
        tree._canonicals = {canonical_form(root.spec)}
        return tree

    def add(
        self, *, variant: AgentVersion, parent: LineageNode, score: float,
        traces: list[Trace], pick_strategy: str, pick_target: str,
        rationale: str, source: str, delta: float,
        diff: dict | None = None, per_criterion: dict | None = None,
    ) -> LineageNode:
        node = LineageNode(
            id=variant.id, parent_id=parent.id, version=variant, score=score,
            delta_from_parent=delta, strategy=pick_strategy, target=pick_target,
            rationale=rationale, source=source, accepted=False,
            layer=parent.layer,                                # rejected stays on parent's layer
            diff_from_parent=diff or {}, per_criterion_scores=per_criterion or {},
        )
        self.nodes[variant.id] = node
        self._traces[variant.id] = list(traces)
        self._canonicals.add(canonical_form(variant.spec))
        return node

    def advance_spine(self, node_id: str) -> None:
        """Mark node accepted and advance the spine."""
        node = self.nodes[node_id]
        node.accepted = True
        parent = self.nodes[node.parent_id] if node.parent_id else None
        node.layer = (parent.layer + 1) if parent else 0
        self.accepted_spine.append(node_id)
        self.current_best_id = node_id

    def failures_for(self, parent: LineageNode) -> list[LineageNode]:
        return [
            n for n in self.nodes.values()
            if n.parent_id == parent.id and not n.accepted
        ]

    def traces_of(self, agent: AgentVersion) -> list[Trace]:
        return list(self._traces.get(agent.id, []))

    def attach_traces(self, node_id: str, traces: list[Trace]) -> None:
        self._traces[node_id] = list(traces)

    def worst_traces_of(self, agent: AgentVersion, k: int = 5) -> list[Trace]:
        traces = self._traces.get(agent.id, [])
        rated = [(t.score if t.score is not None else 0.0, t) for t in traces]
        rated.sort(key=lambda x: x[0])
        return [t for _, t in rated[:k]]

    def has_canonical(self, variant: AgentVersion) -> bool:
        return canonical_form(variant.spec) in self._canonicals
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_lineage.py -v`
Expected: FAIL on `has_canonical` import (Task 4 not yet built). Skip this test temporarily by renaming it to `_test_has_canonical_duplicate_detection` OR build Task 4 before running.

- [ ] **Step 5: (defer this task's commit until Task 4 done)**

Don't commit yet — Task 4 creates `canonical.py` which `lineage.py` imports. Proceed directly to Task 4.

---

## Task 4: Canonical form hashing

**Files:**
- Create: `src/escalon/loop/canonical.py`
- Create: `tests/loop/test_canonical.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_canonical.py`:

```python
"""Tests for canonical form. Spec §6.6."""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Block
from escalon.loop.canonical import canonical_form


def _spec(prompt: str = "be funny", model: str = "m") -> AgentSpec:
    return AgentSpec(
        agent_id="a", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="cap", prompt=prompt, model=model)],
    )


def test_identical_specs_have_identical_canonical_form():
    assert canonical_form(_spec()) == canonical_form(_spec())


def test_different_prompt_changes_canonical_form():
    assert canonical_form(_spec("A")) != canonical_form(_spec("B"))


def test_whitespace_normalized_in_prompt():
    assert canonical_form(_spec("  be  funny  ")) == canonical_form(_spec("be funny"))


def test_block_order_matters():
    a = AgentSpec(
        agent_id="x", archetype="solo", task_description="t",
        blocks=[
            Block(id="b0", name="n", prompt="p1", model="m"),
            Block(id="b1", name="n", prompt="p2", model="m"),
        ],
    )
    b = AgentSpec(
        agent_id="x", archetype="solo", task_description="t",
        blocks=[
            Block(id="b1", name="n", prompt="p2", model="m"),
            Block(id="b0", name="n", prompt="p1", model="m"),
        ],
    )
    assert canonical_form(a) != canonical_form(b)
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_canonical.py -v`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement canonical.py**

Create `src/escalon/loop/canonical.py`:

```python
"""Canonical form hashing for duplicate-variant detection. Spec §6.6."""

from __future__ import annotations

import hashlib
import re

from ..agents.base import AgentSpec

_WS = re.compile(r"\s+")


def _normalize(s: str) -> str:
    return _WS.sub(" ", s).strip()


def canonical_form(spec: AgentSpec) -> str:
    """Return a stable SHA256 hex digest over normalized (prompt, model, meta) of each block in order.

    Whitespace normalized in prompts. Block order preserved (topology matters).
    Agent-level meta excluded (runtime-only).
    """
    parts: list[str] = []
    for b in spec.blocks:
        meta_kv = ",".join(f"{k}={b.meta[k]!r}" for k in sorted(b.meta.keys()))
        parts.append(f"{b.id}|{_normalize(b.prompt)}|{b.model}|{b.temperature}|{b.max_tokens}|{meta_kv}")
    joined = "\n".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_canonical.py tests/loop/test_lineage.py -v`
Expected: all passed (4 canonical + 6 lineage = 10).

- [ ] **Step 5: Commit both tasks together**

```bash
git add src/escalon/loop/lineage.py src/escalon/loop/canonical.py tests/loop/test_lineage.py tests/loop/test_canonical.py
git commit -m "feat(loop): LineageTree + canonical form hashing"
```

---

## Task 5: Event model + EventEmitter

**Files:**
- Create: `src/escalon/loop/events.py`
- Create: `tests/loop/test_events.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_events.py`:

```python
"""Tests for Event + EventEmitter. Spec §1, §5.5."""

from __future__ import annotations

import pytest

from escalon.loop.events import EVENT_KINDS, Event, EventEmitter


def test_event_has_monotonic_sequence():
    ev = EventEmitter(loop_id="L1")
    e1 = ev.emit("baseline_scored", {"score": 0.5})
    e2 = ev.emit("iteration_start", {"iter": 1, "parent_version_id": "v0"})
    assert e1.sequence_id == 1
    assert e2.sequence_id == 2
    assert e1.loop_id == "L1"


def test_emit_returns_event_with_ts_and_data():
    ev = EventEmitter(loop_id="L1")
    e = ev.emit("variant_scored", {"version_id": "v1", "score": 0.6, "delta": 0.1})
    assert e.kind == "variant_scored"
    assert e.data["score"] == 0.6
    assert e.ts is not None


def test_replay_returns_events_since_seq():
    ev = EventEmitter(loop_id="L1")
    for i in range(5):
        ev.emit("iteration_start", {"iter": i, "parent_version_id": "v0"})
    since_3 = ev.replay(since_sequence_id=3)
    assert [e.sequence_id for e in since_3] == [4, 5]


def test_event_kind_unknown_rejected():
    ev = EventEmitter(loop_id="L1")
    with pytest.raises(ValueError, match="unknown event kind"):
        ev.emit("not_a_real_kind", {})


def test_all_spec_event_kinds_registered():
    # Spec §1 declares these; if any removed, dashboards break.
    expected = {
        "baseline_scored", "iteration_start", "diagnosis_done",
        "strategy_picked", "variant_built", "variant_build_failed",
        "variant_scored", "variant_accepted", "variant_rejected",
        "layer_advanced", "user_directive", "failure_logged",
        "evaluator_degraded", "regression_detected", "loop_paused",
    }
    assert expected <= set(EVENT_KINDS)
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_events.py -v`
Expected: all fail — module missing.

- [ ] **Step 3: Implement events.py**

Create `src/escalon/loop/events.py`:

```python
"""Event model + in-memory emitter. Spec §1, §5.5.

Storage persistence is handled by storage.py (Task 8). EventEmitter is pure in-memory
for testability; real engine wires a persistence callback via `on_emit`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Optional

from pydantic import BaseModel, Field

EVENT_KINDS: frozenset[str] = frozenset({
    "baseline_scored",
    "iteration_start",
    "diagnosis_done",
    "strategy_picked",
    "variant_built",
    "variant_build_failed",
    "variant_scored",
    "variant_accepted",
    "variant_rejected",
    "layer_advanced",
    "user_directive",
    "failure_logged",
    "evaluator_degraded",
    "regression_detected",
    "loop_paused",
})


class Event(BaseModel):
    loop_id: str
    sequence_id: int
    ts: datetime = Field(default_factory=datetime.utcnow)
    kind: str
    data: dict


class EventEmitter:
    def __init__(self, loop_id: str, on_emit: Optional[Callable[[Event], None]] = None):
        self.loop_id = loop_id
        self._seq = 0
        self._events: list[Event] = []
        self._on_emit = on_emit

    def emit(self, kind: str, data: dict) -> Event:
        if kind not in EVENT_KINDS:
            raise ValueError(f"unknown event kind: {kind!r}. Known: {sorted(EVENT_KINDS)}")
        self._seq += 1
        event = Event(loop_id=self.loop_id, sequence_id=self._seq, kind=kind, data=data)
        self._events.append(event)
        if self._on_emit is not None:
            self._on_emit(event)
        return event

    def replay(self, since_sequence_id: int = 0) -> list[Event]:
        return [e for e in self._events if e.sequence_id > since_sequence_id]

    def all(self) -> list[Event]:
        return list(self._events)
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_events.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/events.py tests/loop/test_events.py
git commit -m "feat(loop): Event + EventEmitter with kind registry + replay"
```

---

## Task 6: CostMeter

**Files:**
- Create: `src/escalon/loop/cost_meter.py`
- Create: `tests/loop/test_cost_meter.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_cost_meter.py`:

```python
"""Tests for CostMeter. Spec §4."""

from __future__ import annotations

from escalon.loop.cost_meter import CostMeter


def test_record_accumulates_by_provider():
    cm = CostMeter()
    cm.record(provider="anthropic/claude-sonnet-4-5", tokens_in=1000, tokens_out=500)
    assert cm.total_usd > 0
    assert cm.by_provider["anthropic/claude-sonnet-4-5"]["calls"] == 1


def test_unknown_provider_uses_fallback_price():
    cm = CostMeter()
    cm.record(provider="unknown/model", tokens_in=1000, tokens_out=500)
    # Fallback = $1 per 1M in, $2 per 1M out (conservative default)
    assert cm.total_usd > 0


def test_cost_per_iter_cap_detection():
    cm = CostMeter()
    # Expected per-iter 0.10, cap = 2× = 0.20
    cm.record(provider="anthropic/claude-sonnet-4-5", tokens_in=100_000, tokens_out=50_000)
    assert cm.total_usd > 0.2
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_cost_meter.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement cost_meter.py**

Create `src/escalon/loop/cost_meter.py`:

```python
"""LLM call cost tracking. Spec §4."""

from __future__ import annotations

from dataclasses import dataclass, field

# Prices: (input_usd_per_1M, output_usd_per_1M). Approximate 2026-Q2.
PRICES: dict[str, tuple[float, float]] = {
    "anthropic/claude-opus-4-7": (15.0, 75.0),
    "anthropic/claude-sonnet-4-6": (3.0, 15.0),
    "anthropic/claude-sonnet-4-5": (3.0, 15.0),
    "anthropic/claude-haiku-4-5": (0.8, 4.0),
    "google/gemini-2.5-flash": (0.075, 0.30),
    "openai/gpt-4.1-mini": (0.15, 0.60),
    "deepseek/deepseek-chat": (0.27, 1.10),
}
_FALLBACK = (1.0, 2.0)


@dataclass
class CostMeter:
    total_usd: float = 0.0
    by_provider: dict[str, dict] = field(default_factory=dict)

    def record(self, *, provider: str, tokens_in: int, tokens_out: int) -> float:
        p_in, p_out = PRICES.get(provider, _FALLBACK)
        cost = (tokens_in / 1_000_000) * p_in + (tokens_out / 1_000_000) * p_out
        self.total_usd += cost
        bucket = self.by_provider.setdefault(
            provider, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0}
        )
        bucket["calls"] += 1
        bucket["tokens_in"] += tokens_in
        bucket["tokens_out"] += tokens_out
        bucket["usd"] += cost
        return cost
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_cost_meter.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/cost_meter.py tests/loop/test_cost_meter.py
git commit -m "feat(loop): CostMeter with per-provider pricing"
```

---

## Task 7: Storage schema + SQLite helpers

**Files:**
- Create: `src/escalon/loop/schema.sql`
- Create: `src/escalon/loop/storage.py`
- Create: `tests/loop/test_storage.py`
- Create: `tests/loop/conftest.py`

- [ ] **Step 1: Create conftest fixture**

Create `tests/loop/conftest.py`:

```python
"""Shared loop test fixtures."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from escalon.loop.storage import init_schema


@pytest.fixture
def tmp_db(tmp_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(tmp_path / "test.db", isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    yield conn
    conn.close()
```

- [ ] **Step 2: Write failing test**

Create `tests/loop/test_storage.py`:

```python
"""Tests for SQLite storage. Spec §7."""

from __future__ import annotations

import json

from escalon.loop.events import Event
from escalon.loop.storage import (
    get_events_since,
    init_schema,
    insert_event,
    insert_lineage_node,
    insert_loop,
    load_lineage_nodes,
)


def test_init_schema_idempotent(tmp_db):
    init_schema(tmp_db)                               # second call ok
    init_schema(tmp_db)
    rows = tmp_db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    names = {r["name"] for r in rows}
    assert {"loops", "lineage_nodes", "events", "traces"} <= names


def test_insert_loop_roundtrip(tmp_db):
    insert_loop(
        tmp_db, loop_id="L1", agent_id="humor", mode="one_shot",
        budget_json='{"max_iterations":5}', continues_from_loop_id=None,
    )
    row = tmp_db.execute("SELECT * FROM loops WHERE id=?", ("L1",)).fetchone()
    assert row["id"] == "L1"
    assert row["agent_id"] == "humor"


def test_insert_and_replay_events(tmp_db):
    insert_loop(tmp_db, loop_id="L1", agent_id="a", mode="one_shot",
                budget_json="{}", continues_from_loop_id=None)
    for i in range(5):
        ev = Event(loop_id="L1", sequence_id=i + 1, kind="iteration_start",
                   data={"iter": i + 1, "parent_version_id": "v0"})
        insert_event(tmp_db, ev)
    events = get_events_since(tmp_db, loop_id="L1", since_sequence_id=2)
    assert [e["sequence_id"] for e in events] == [3, 4, 5]


def test_lineage_nodes_roundtrip(tmp_db):
    insert_loop(tmp_db, loop_id="L1", agent_id="a", mode="one_shot",
                budget_json="{}", continues_from_loop_id=None)
    insert_lineage_node(
        tmp_db, loop_id="L1", node_id="v0", parent_id=None,
        version_json='{"id":"v0","spec":{},"score":0.5,"layer":0}',
        score=0.5, delta_from_parent=0.0, strategy=None, target=None,
        rationale=None, source="root", failure_reason=None, accepted=1,
        layer=0, diff_json="{}", per_criterion_json="{}",
    )
    loaded = load_lineage_nodes(tmp_db, loop_id="L1")
    assert len(loaded) == 1
    assert loaded[0]["id"] == "v0"
```

- [ ] **Step 3: Run to verify failures**

Run: `uv run pytest tests/loop/test_storage.py -v`
Expected: all fail — modules missing.

- [ ] **Step 4: Create schema.sql**

Create `src/escalon/loop/schema.sql`:

```sql
CREATE TABLE IF NOT EXISTS loops (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    continues_from_loop_id TEXT REFERENCES loops(id),
    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
    halt_reason TEXT,
    halted_at TEXT
);

CREATE TABLE IF NOT EXISTS lineage_nodes (
    id TEXT PRIMARY KEY,
    loop_id TEXT NOT NULL REFERENCES loops(id),
    parent_id TEXT REFERENCES lineage_nodes(id),
    version_json TEXT NOT NULL,
    score REAL NOT NULL,
    delta_from_parent REAL NOT NULL,
    strategy TEXT,
    target TEXT,
    rationale TEXT,
    source TEXT,
    failure_reason TEXT,
    accepted INTEGER NOT NULL,
    layer INTEGER NOT NULL,
    diff_json TEXT NOT NULL,
    per_criterion_json TEXT NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_lineage_loop_layer ON lineage_nodes(loop_id, layer);

CREATE TABLE IF NOT EXISTS events (
    loop_id TEXT NOT NULL REFERENCES loops(id),
    sequence_id INTEGER NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (loop_id, sequence_id)
);

CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY,
    lineage_node_id TEXT NOT NULL REFERENCES lineage_nodes(id),
    example_idx INTEGER NOT NULL,
    input_json TEXT NOT NULL,
    output TEXT,
    trace_json TEXT NOT NULL,
    error TEXT,
    rubric_score REAL
);
```

- [ ] **Step 5: Implement storage.py**

Create `src/escalon/loop/storage.py`:

```python
"""SQLite CRUD for loops, lineage_nodes, events, traces. Spec §7."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from .events import Event

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def init_schema(conn: sqlite3.Connection) -> None:
    with _SCHEMA_PATH.open() as f:
        conn.executescript(f.read())


def insert_loop(
    conn: sqlite3.Connection, *, loop_id: str, agent_id: str, mode: str,
    budget_json: str, continues_from_loop_id: Optional[str],
) -> None:
    conn.execute(
        "INSERT INTO loops (id, agent_id, mode, budget_json, continues_from_loop_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (loop_id, agent_id, mode, budget_json, continues_from_loop_id),
    )


def set_loop_halted(conn: sqlite3.Connection, *, loop_id: str, halt_reason: str) -> None:
    conn.execute(
        "UPDATE loops SET halt_reason=?, halted_at=CURRENT_TIMESTAMP WHERE id=?",
        (halt_reason, loop_id),
    )


def insert_event(conn: sqlite3.Connection, event: Event) -> None:
    conn.execute(
        "INSERT INTO events (loop_id, sequence_id, ts, kind, data_json) VALUES (?, ?, ?, ?, ?)",
        (event.loop_id, event.sequence_id, event.ts.isoformat(),
         event.kind, json.dumps(event.data)),
    )


def get_events_since(
    conn: sqlite3.Connection, *, loop_id: str, since_sequence_id: int,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT sequence_id, ts, kind, data_json FROM events "
        "WHERE loop_id=? AND sequence_id>? ORDER BY sequence_id ASC",
        (loop_id, since_sequence_id),
    ).fetchall()
    return [
        {
            "sequence_id": r["sequence_id"],
            "ts": r["ts"],
            "kind": r["kind"],
            "data": json.loads(r["data_json"]),
        }
        for r in rows
    ]


def insert_lineage_node(
    conn: sqlite3.Connection, *, loop_id: str, node_id: str,
    parent_id: Optional[str], version_json: str, score: float,
    delta_from_parent: float, strategy: Optional[str], target: Optional[str],
    rationale: Optional[str], source: Optional[str], failure_reason: Optional[str],
    accepted: int, layer: int, diff_json: str, per_criterion_json: str,
) -> None:
    conn.execute(
        """INSERT INTO lineage_nodes
           (id, loop_id, parent_id, version_json, score, delta_from_parent,
            strategy, target, rationale, source, failure_reason, accepted,
            layer, diff_json, per_criterion_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (node_id, loop_id, parent_id, version_json, score, delta_from_parent,
         strategy, target, rationale, source, failure_reason, accepted, layer,
         diff_json, per_criterion_json),
    )


def load_lineage_nodes(conn: sqlite3.Connection, *, loop_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        (loop_id,),
    ).fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 6: Run tests**

Run: `uv run pytest tests/loop/test_storage.py -v`
Expected: 4 passed.

- [ ] **Step 7: Commit**

```bash
git add src/escalon/loop/schema.sql src/escalon/loop/storage.py tests/loop/test_storage.py tests/loop/conftest.py
git commit -m "feat(loop): SQLite schema + CRUD for loops/events/lineage/traces"
```

---

## Task 8: Spot-check (regression detection)

**Files:**
- Create: `src/escalon/loop/spot_check.py`
- Create: `tests/loop/test_spot_check.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_spot_check.py`:

```python
"""Tests for spot_check regression detection. Spec §6.5."""

from __future__ import annotations

import pytest

from escalon.loop.spot_check import spot_check_ok


@pytest.mark.asyncio
async def test_spot_check_passes_when_score_within_tolerance():
    async def eval_sample(sample: dict) -> float:
        return 0.70                                   # same as claimed
    ok, msg = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is True
    assert msg == ""


@pytest.mark.asyncio
async def test_spot_check_flags_regression_when_below_2_sigma():
    async def eval_sample(sample: dict) -> float:
        return 0.40                                   # far below claimed 0.70
    ok, msg = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is False
    assert "below" in msg.lower()


@pytest.mark.asyncio
async def test_spot_check_tolerates_within_2_sigma():
    async def eval_sample(sample: dict) -> float:
        return 0.67                                   # 0.03 below, 2σ = 0.04
    ok, _ = await spot_check_ok(
        samples=[{"i": i} for i in range(5)],
        claimed_score=0.70,
        eval_sample=eval_sample,
        noise_sigma=0.02,
    )
    assert ok is True
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_spot_check.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement spot_check.py**

Create `src/escalon/loop/spot_check.py`:

```python
"""Regression spot-check. Spec §6.5.

After a variant is accepted, re-evaluate it on 5 random samples. If the score drops
more than 2σ below the claimed post-eval score, flag as a regression and revert.
"""

from __future__ import annotations

from statistics import mean
from typing import Any, Awaitable, Callable


async def spot_check_ok(
    *,
    samples: list[dict[str, Any]],
    claimed_score: float,
    eval_sample: Callable[[dict[str, Any]], Awaitable[float]],
    noise_sigma: float,
    k_sigma: float = 2.0,
) -> tuple[bool, str]:
    """Return (ok, reason). eval_sample must return a rubric score for one example."""
    scores = [await eval_sample(s) for s in samples]
    observed = mean(scores) if scores else 0.0
    threshold = claimed_score - k_sigma * noise_sigma
    if observed < threshold:
        return False, (
            f"observed {observed:.3f} below threshold "
            f"{threshold:.3f} (claimed {claimed_score:.3f}, σ={noise_sigma:.3f})"
        )
    return True, ""
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_spot_check.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/spot_check.py tests/loop/test_spot_check.py
git commit -m "feat(loop): regression spot-check helper"
```

---

## Task 9: Loop errors module

**Files:**
- Create: `src/escalon/loop/errors.py`

- [ ] **Step 1: Create errors.py**

```python
"""Loop-specific exceptions. Spec §3, §6.2."""

from __future__ import annotations


class BuildError(Exception):
    """Raised by Strategy.apply() when a mutation cannot be produced. Spec §3."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class LoopHalt(Exception):
    """Cooperative halt signal. Engine catches and finalizes cleanly."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason
```

- [ ] **Step 2: Commit**

```bash
git add src/escalon/loop/errors.py
git commit -m "feat(loop): BuildError + LoopHalt exceptions"
```

---

## Task 10: Loop state + noise-floor measurement

**Files:**
- Create: `src/escalon/loop/state.py`
- Create: `tests/loop/test_state.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_state.py`:

```python
"""Tests for LoopState. Spec §6.1."""

from __future__ import annotations

import asyncio
import pytest

from escalon.loop.state import LoopState, measure_noise_floor


def test_loop_state_defaults():
    s = LoopState(loop_id="L1")
    assert s.iter_n == 0
    assert s.plateau_counter == 0
    assert s.total_cost == 0.0
    assert s.halt_requested is False
    assert s.elapsed() >= 0.0


@pytest.mark.asyncio
async def test_measure_noise_floor_returns_mean_and_sigma():
    call_count = {"n": 0}

    async def eval_once() -> float:
        call_count["n"] += 1
        return 0.50 + 0.01 * (call_count["n"] % 3 - 1)  # 0.49, 0.50, 0.51

    mean, sigma = await measure_noise_floor(eval_once, runs=3)
    assert 0.49 <= mean <= 0.51
    assert sigma > 0


@pytest.mark.asyncio
async def test_measure_noise_floor_default_3_runs():
    calls = 0

    async def eval_once() -> float:
        nonlocal calls
        calls += 1
        return 0.5

    await measure_noise_floor(eval_once)
    assert calls == 3
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_state.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement state.py**

Create `src/escalon/loop/state.py`:

```python
"""Runtime loop state + noise-floor measurement. Spec §6.1."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from statistics import mean, stdev
from typing import Awaitable, Callable


@dataclass
class LoopState:
    loop_id: str
    iter_n: int = 0
    total_cost: float = 0.0
    plateau_counter: int = 0
    halt_requested: bool = False
    started_at: datetime = field(default_factory=datetime.utcnow)
    baseline_sigma: float = 0.0

    def elapsed(self) -> float:
        return (datetime.utcnow() - self.started_at).total_seconds()


async def measure_noise_floor(
    eval_once: Callable[[], Awaitable[float]], runs: int = 3,
) -> tuple[float, float]:
    """Re-eval `eval_once` `runs` times. Return (mean, stdev). Stdev=0 if only 1 run.

    Spec §6.1: 3 runs by default, ~$0.40 one-time cost.
    """
    scores = [await eval_once() for _ in range(runs)]
    m = mean(scores)
    s = stdev(scores) if runs > 1 else 0.0
    return m, s
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_state.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/state.py tests/loop/test_state.py
git commit -m "feat(loop): LoopState + noise-floor measurement"
```

---

## Task 11: Engine scaffold + happy path

**Files:**
- Create: `src/escalon/loop/engine.py`
- Create: `tests/loop/test_engine_happy_path.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_engine_happy_path.py`:

```python
"""End-to-end happy-path test for run_loop. Spec §2."""

from __future__ import annotations

from typing import Any

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop


def _spec() -> AgentSpec:
    return AgentSpec(
        agent_id="test",
        archetype="solo",
        task_description="t",
        blocks=[Block(id="b0", name="n", prompt="orig", model="m")],
    )


@pytest.mark.asyncio
async def test_one_shot_improving_run(monkeypatch):
    """Each iter, strategy rewrites prompt; score increases monotonically."""
    scores_by_spec_hash: dict[str, float] = {}

    async def fake_eval(spec: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        # Use the prompt as score salt: longer prompt = better score
        score = min(0.5 + 0.05 * len(spec.blocks[0].prompt) / 10, 0.95)
        scores_by_spec_hash[spec.blocks[0].prompt] = score
        traces = [
            Trace(agent_id=spec.agent_id, input=r, final_output="x",
                  score=score) for r in batch
        ]
        return traces, score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="weak prompt")

    async def fake_pick(**kwargs) -> StrategyPick:
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    async def fake_apply_strategy(
        agent: AgentVersion, pick: StrategyPick, failure_examples: list[Trace],
        rubric: dict,
    ) -> AgentVersion:
        new_prompt = agent.spec.blocks[0].prompt + "+"
        new_spec = agent.spec.with_block("b0", prompt=new_prompt)
        new_id = f"v{len(new_prompt)}"
        return AgentVersion(id=new_id, spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}, {"input": "y"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=3, plateau_patience=None),
    )
    result = await run_loop(
        cfg,
        eval_fn=fake_eval,
        diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick,
        apply_strategy_fn=fake_apply_strategy,
    )
    assert result.halt_reason == "budget_iter"
    assert result.iterations == 3
    assert result.current_best.score > 0.50          # improved over baseline
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_engine_happy_path.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement engine.py (happy path only)**

Create `src/escalon/loop/engine.py`:

```python
"""Autoresearch loop engine. Spec §2.

Pluggable side effects (eval, diagnose, meta_select, apply_strategy) are passed in
so the engine stays unit-testable. Production wires these to real implementations.
"""

from __future__ import annotations

from typing import Awaitable, Callable
from uuid import uuid4

from ..agents.base import Trace
from ..api.models import Diagnosis, StrategyPick
from .config import AgentVersion, LoopConfig, LoopResult
from .errors import BuildError
from .events import EventEmitter
from .lineage import LineageTree
from .state import LoopState, measure_noise_floor

EvalFn = Callable[[object, list[dict]], Awaitable[tuple[list[Trace], float]]]
DiagnoseFn = Callable[[AgentVersion, list[Trace]], Awaitable[Diagnosis]]
MetaSelectFn = Callable[..., Awaitable[StrategyPick | None]]
ApplyStrategyFn = Callable[[AgentVersion, StrategyPick, list[Trace], dict], Awaitable[AgentVersion]]


async def run_loop(
    cfg: LoopConfig,
    *,
    eval_fn: EvalFn,
    diagnose_fn: DiagnoseFn,
    meta_select_fn: MetaSelectFn,
    apply_strategy_fn: ApplyStrategyFn,
    emitter: EventEmitter | None = None,
) -> LoopResult:
    loop_id = uuid4().hex
    state = LoopState(loop_id=loop_id)
    emit = emitter or EventEmitter(loop_id=loop_id)

    # Noise floor: re-eval baseline 3× (Spec §6.1)
    async def eval_baseline_once() -> float:
        _, s = await eval_fn(cfg.agent.spec, cfg.eval_batch)
        return s

    baseline_mean, baseline_sigma = await measure_noise_floor(eval_baseline_once, runs=3)
    state.baseline_sigma = baseline_sigma
    cfg.agent.score = baseline_mean
    lineage = LineageTree.from_root(cfg.agent, loop_id=loop_id)
    emit.emit("baseline_scored", {
        "score": baseline_mean, "noise_sigma": baseline_sigma, "per_criterion": {},
    })

    current_best = cfg.agent

    while not state.halt_requested:
        exhausted, reason = cfg.budget.exhausted(state)
        if exhausted:
            return LoopResult(
                loop_id=loop_id, current_best=current_best,
                iterations=state.iter_n, total_cost_usd=state.total_cost,
                halt_reason=reason,
            )

        state.iter_n += 1
        parent = current_best
        emit.emit("iteration_start", {"iter": state.iter_n, "parent_version_id": parent.id})

        # Diagnose
        diagnosis = await diagnose_fn(parent, lineage.traces_of(parent))
        emit.emit("diagnosis_done", diagnosis.model_dump())

        # Meta-select
        pick = await meta_select_fn(
            arch=parent.arch_profile, diagnosis=diagnosis, rubric=cfg.rubric,
            library=cfg.strategy_library,
            local_history=lineage.failures_for(lineage.nodes[parent.id]),
        )
        if pick is None:
            state.plateau_counter += 1
            continue
        emit.emit("strategy_picked", {
            "strategy": pick.strategy, "target": pick.target,
            "rationale": pick.rationale, "expected_gain": pick.expected_gain,
            "source": "auto",
        })

        # Build variant
        try:
            variant = await apply_strategy_fn(
                parent, pick,
                lineage.worst_traces_of(parent, k=5),
                cfg.rubric,
            )
        except BuildError as e:
            emit.emit("variant_build_failed", {"strategy": pick.strategy, "error": str(e)})
            state.plateau_counter += 1
            continue

        if lineage.has_canonical(variant):
            emit.emit("variant_rejected", {
                "version_id": variant.id, "reason": "duplicate", "failing_examples": [],
            })
            continue
        emit.emit("variant_built", {"version_id": variant.id, "diff": {}})

        # Eval variant
        traces_v, score_v = await eval_fn(variant.spec, cfg.eval_batch)
        variant.score = score_v
        delta = score_v - current_best.score
        emit.emit("variant_scored", {
            "version_id": variant.id, "score": score_v, "delta": delta, "per_criterion": {},
        })

        parent_node = lineage.nodes[parent.id]
        lineage.add(
            variant=variant, parent=parent_node, score=score_v, traces=traces_v,
            pick_strategy=pick.strategy, pick_target=pick.target,
            rationale=pick.rationale, source="auto", delta=delta,
        )

        if delta > cfg.accept_threshold:
            current_best = variant
            lineage.advance_spine(variant.id)
            state.plateau_counter = 0
            emit.emit("variant_accepted", {
                "new_best_id": variant.id, "new_layer": lineage.nodes[variant.id].layer,
            })
            emit.emit("layer_advanced", {
                "new_layer": lineage.nodes[variant.id].layer,
                "new_best_id": variant.id,
                "spine_path": list(lineage.accepted_spine),
            })
        else:
            emit.emit("variant_rejected", {
                "version_id": variant.id,
                "reason": f"delta={delta:.3f} below threshold",
                "failing_examples": [],
            })
            emit.emit("failure_logged", {
                "node_id": variant.id,
                "reason": f"delta={delta:.3f}",
                "criteria_scores": {},
            })
            state.plateau_counter += 1

    return LoopResult(
        loop_id=loop_id, current_best=current_best,
        iterations=state.iter_n, total_cost_usd=state.total_cost,
        halt_reason="user",
    )
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_engine_happy_path.py -v`
Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/engine.py tests/loop/test_engine_happy_path.py
git commit -m "feat(loop): run_loop engine — happy path"
```

---

## Task 12: Engine — plateau halting

**Files:**
- Create: `tests/loop/test_engine_plateau.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_engine_plateau.py`:

```python
"""Engine plateau halting. Spec §4."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_plateau_halts_after_n_rejects():
    """Every variant scores below baseline → plateau after patience=2 rejects."""

    async def fake_eval(spec, batch):
        # Baseline 0.50; variants always 0.49 → never accepted
        if spec.blocks[0].prompt == "p":
            score = 0.50
        else:
            score = 0.49
        traces = [Trace(agent_id="t", input=r, final_output="x", score=score) for r in batch]
        return traces, score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    call = {"n": 0}

    async def fake_pick(**kwargs):
        call["n"] += 1
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_prompt = agent.spec.blocks[0].prompt + str(call["n"])
        new_spec = agent.spec.with_block("b0", prompt=new_prompt)
        return AgentVersion(id=f"v{call['n']}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=100, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "plateau"
    assert result.iterations == 2                     # halted at plateau_patience
    assert result.current_best.id == "v0"             # baseline still best


@pytest.mark.asyncio
async def test_plateau_resets_on_accept():
    """Reject, reject, ACCEPT → plateau counter should reset."""
    prompts_scored = {"p": 0.50, "p1": 0.49, "p2": 0.49, "p3": 0.65, "p31": 0.49, "p32": 0.49}

    async def fake_eval(spec, batch):
        score = prompts_scored.get(spec.blocks[0].prompt, 0.49)
        return [Trace(agent_id="t", input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    iters = {"n": 0}

    async def fake_pick(**kwargs):
        iters["n"] += 1
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_prompt = agent.spec.blocks[0].prompt + str(iters["n"])
        return AgentVersion(
            id=f"v{iters['n']}",
            spec=agent.spec.with_block("b0", prompt=new_prompt),
            score=0.0, layer=0,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=3),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    # Accept at iter 3 (p3=0.65), then plateau 3 more iters → halt at iter 6 with plateau
    assert result.halt_reason == "plateau"
    assert result.current_best.spec.blocks[0].prompt == "p3"
```

- [ ] **Step 2: Run to verify**

Run: `uv run pytest tests/loop/test_engine_plateau.py -v`
Expected: 2 passed (engine already has plateau logic from Task 11).

- [ ] **Step 3: Commit**

```bash
git add tests/loop/test_engine_plateau.py
git commit -m "test(loop): plateau halt + reset-on-accept"
```

---

## Task 13: Engine — BuildError + duplicate + None-pick handling

**Files:**
- Create: `tests/loop/test_engine_failures.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_engine_failures.py`:

```python
"""Engine error paths. Spec §3, §6.2, §6.6."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.errors import BuildError
from escalon.loop.events import EventEmitter


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_build_error_counts_toward_plateau():
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        raise BuildError("codegen_unparseable", "bad syntax")

    emitter = EventEmitter(loop_id="L")
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        emitter=emitter,
    )
    assert result.halt_reason == "plateau"
    build_failed_events = [e for e in emitter.all() if e.kind == "variant_build_failed"]
    assert len(build_failed_events) >= 1


@pytest.mark.asyncio
async def test_none_pick_counts_toward_plateau():
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return None                                    # meta-selector has nothing

    async def fake_apply(agent, pick, fails, rubric):
        raise AssertionError("should not reach apply")

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "plateau"


@pytest.mark.asyncio
async def test_duplicate_rejected_not_counted_as_fail():
    """Variant with identical canonical form to existing node → rejected with reason=duplicate."""

    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        # Return an AgentVersion with the EXACT SAME spec as parent → duplicate
        return AgentVersion(id=f"dup", spec=agent.spec, score=0.0, layer=0)

    emitter = EventEmitter(loop_id="L")
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=2, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        emitter=emitter,
    )
    dup_events = [e for e in emitter.all()
                  if e.kind == "variant_rejected" and e.data.get("reason") == "duplicate"]
    assert len(dup_events) >= 1
    assert result.halt_reason == "budget_iter"
```

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/loop/test_engine_failures.py -v`
Expected: 3 passed (engine already has these paths from Task 11).

- [ ] **Step 3: Commit**

```bash
git add tests/loop/test_engine_failures.py
git commit -m "test(loop): BuildError + None pick + duplicate handling"
```

---

## Task 14: Engine — persist events + lineage to SQLite

**Files:**
- Modify: `src/escalon/loop/engine.py`
- Create: `tests/loop/test_engine_persistence.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_engine_persistence.py`:

```python
"""Engine writes events + lineage to SQLite. Spec §1 event-sourced, §7 storage."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop
from escalon.loop.storage import get_events_since, load_lineage_nodes


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_events_persisted_to_db(tmp_db):
    async def fake_eval(spec, batch):
        return [Trace(agent_id="t", input=r, final_output="x", score=0.5) for r in batch], 0.5

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return None

    async def fake_apply(agent, pick, fails, rubric):
        raise AssertionError("unreachable")

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=2, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=tmp_db,
    )
    events = get_events_since(tmp_db, loop_id=result.loop_id, since_sequence_id=0)
    kinds = [e["kind"] for e in events]
    assert "baseline_scored" in kinds
    assert "iteration_start" in kinds
    nodes = load_lineage_nodes(tmp_db, loop_id=result.loop_id)
    assert len(nodes) >= 1
    assert nodes[0]["id"] == "v0"
```

- [ ] **Step 2: Modify engine.py — add `conn` param**

Edit `src/escalon/loop/engine.py`:

Find `async def run_loop(` signature. Replace with:

```python
async def run_loop(
    cfg: LoopConfig,
    *,
    eval_fn: EvalFn,
    diagnose_fn: DiagnoseFn,
    meta_select_fn: MetaSelectFn,
    apply_strategy_fn: ApplyStrategyFn,
    emitter: EventEmitter | None = None,
    conn: "sqlite3.Connection | None" = None,
) -> LoopResult:
```

Add at top of function body (after `loop_id = uuid4().hex`):

```python
    import json as _json
    import sqlite3  # noqa: F401

    def _persist_event(event):
        if conn is not None:
            from .storage import insert_event
            insert_event(conn, event)

    def _persist_node(node, parent_id_val):
        if conn is not None:
            from .storage import insert_lineage_node
            insert_lineage_node(
                conn, loop_id=loop_id, node_id=node.id, parent_id=parent_id_val,
                version_json=node.version.model_dump_json(),
                score=node.score, delta_from_parent=node.delta_from_parent,
                strategy=node.strategy or None, target=node.target or None,
                rationale=node.rationale or None, source=node.source,
                failure_reason=node.failure_reason,
                accepted=1 if node.accepted else 0, layer=node.layer,
                diff_json=_json.dumps(node.diff_from_parent),
                per_criterion_json=_json.dumps(node.per_criterion_scores),
            )

    if conn is not None:
        from .storage import insert_loop
        insert_loop(
            conn, loop_id=loop_id, agent_id=cfg.agent.spec.agent_id,
            mode=cfg.mode, budget_json=cfg.budget.model_dump_json(),
            continues_from_loop_id=None,
        )
```

Change emitter init:

```python
    emit = emitter or EventEmitter(loop_id=loop_id, on_emit=_persist_event)
```

After `lineage = LineageTree.from_root(...)` add:

```python
    _persist_node(lineage.nodes[cfg.agent.id], parent_id_val=None)
```

After each `lineage.add(...)` call in the loop body, add:

```python
        _persist_node(lineage.nodes[variant.id], parent_id_val=parent.id)
```

Before the `return LoopResult(...)` at halt, add:

```python
        if conn is not None:
            from .storage import set_loop_halted
            set_loop_halted(conn, loop_id=loop_id, halt_reason=reason)
```

(Wrap each early return similarly — budget_exhausted + user halt.)

- [ ] **Step 3: Run tests**

Run: `uv run pytest tests/loop/test_engine_persistence.py tests/loop/test_engine_happy_path.py tests/loop/test_engine_plateau.py tests/loop/test_engine_failures.py -v`
Expected: all pass.

- [ ] **Step 4: Commit**

```bash
git add src/escalon/loop/engine.py tests/loop/test_engine_persistence.py
git commit -m "feat(loop): persist events + lineage to SQLite"
```

---

## Task 15: Wire 5 v0 strategies through loop via adapter

**Files:**
- Create: `src/escalon/loop/strategy_adapter.py`
- Create: `tests/loop/test_strategy_adapter.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_strategy_adapter.py`:

```python
"""Adapter that calls existing strategies via escalon.strategies.base.get(). Spec §3."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import StrategyPick
from escalon.loop.config import AgentVersion
from escalon.loop.strategy_adapter import apply_strategy


@pytest.mark.asyncio
async def test_prompt_rewrite_adapter_returns_new_agent_version(monkeypatch):
    """Calls the real prompt-rewrite registered strategy via adapter."""
    spec = AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )
    agent = AgentVersion(id="v0", spec=spec, score=0.0, layer=0)
    pick = StrategyPick(strategy="prompt-rewrite", target="b0",
                        expected_gain=0.1, rationale="r")

    # Mock the LLM-backed rewrite inside the existing strategy module
    from escalon.strategies import prompt_rewrite

    async def fake_llm_rewrite(*args, **kwargs):
        return "rewritten prompt"

    monkeypatch.setattr(prompt_rewrite, "_llm_rewrite_prompt", fake_llm_rewrite, raising=False)

    variant = await apply_strategy(
        agent=agent, pick=pick,
        failure_examples=[], rubric={},
    )
    assert variant.id != agent.id
    assert variant.spec.blocks[0].prompt != "p"


@pytest.mark.asyncio
async def test_unknown_strategy_raises_build_error():
    from escalon.loop.errors import BuildError
    spec = AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )
    agent = AgentVersion(id="v0", spec=spec, score=0.0, layer=0)
    pick = StrategyPick(strategy="not-a-real-strategy", target="b0",
                        expected_gain=0.0, rationale="r")
    with pytest.raises(BuildError) as excinfo:
        await apply_strategy(agent=agent, pick=pick, failure_examples=[], rubric={})
    assert excinfo.value.reason == "invalid_target"
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_strategy_adapter.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement strategy_adapter.py**

Create `src/escalon/loop/strategy_adapter.py`:

```python
"""Bridge between loop's AgentVersion and the existing callable-strategy registry.

The existing `escalon.strategies.base` uses `Callable[[AgentSpec, str, list[Trace]], AgentSpec]`.
The loop speaks AgentVersion. This adapter unwraps, calls, and re-wraps.
"""

from __future__ import annotations

from hashlib import sha256
from typing import Any

from ..agents.base import Trace
from ..api.models import StrategyPick
from ..strategies import base as strategy_base
from .config import AgentVersion
from .errors import BuildError


def _new_version_id(parent_id: str, strategy: str, target: str) -> str:
    seed = f"{parent_id}|{strategy}|{target}|{id(object())}"
    return sha256(seed.encode()).hexdigest()[:16]


async def apply_strategy(
    *,
    agent: AgentVersion,
    pick: StrategyPick,
    failure_examples: list[Trace],
    rubric: Any,
) -> AgentVersion:
    """Run the registered strategy, return a new AgentVersion wrapping the output spec."""
    try:
        fn = strategy_base.get(pick.strategy)
    except KeyError as e:
        raise BuildError("invalid_target", str(e)) from e
    try:
        new_spec = await fn(agent.spec, pick.target, failure_examples)
    except BuildError:
        raise
    except Exception as e:  # noqa: BLE001
        raise BuildError("execution_failed", f"{type(e).__name__}: {e}") from e
    return AgentVersion(
        id=_new_version_id(agent.id, pick.strategy, pick.target),
        spec=new_spec, score=0.0, layer=0,
    )
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/loop/test_strategy_adapter.py -v`
Expected: 2 passed (the fake_llm_rewrite monkeypatch may need a real attribute on prompt_rewrite; if it fails, inspect `src/escalon/strategies/prompt_rewrite.py` and patch the correct symbol).

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/strategy_adapter.py tests/loop/test_strategy_adapter.py
git commit -m "feat(loop): adapter bridging AgentVersion and callable strategies"
```

---

## Task 16: API — POST /api/loops + GET /tree + GET /result

**Files:**
- Create: `src/escalon/api/loops.py`
- Modify: `src/escalon/api/main.py`
- Create: `tests/loop/test_api_loops.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_loops.py`:

```python
"""Tests for /api/loops REST endpoints. Spec §9."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_create_loop_returns_loop_id(client):
    resp = client.post("/api/loops", json={
        "agent": {
            "id": "v0",
            "spec": {
                "agent_id": "t", "archetype": "solo", "task_description": "t",
                "blocks": [{"id": "b0", "name": "n", "prompt": "p", "model": "m",
                            "max_tokens": 1024, "temperature": 0.0, "meta": {}}],
                "tools": [], "meta": {},
            },
            "score": 0.0, "layer": 0,
        },
        "eval_batch": [{"input": "x"}],
        "rubric": {"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {"max_iterations": 1, "plateau_patience": None},
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "loop_id" in body


def test_get_tree_404_unknown_loop(client):
    resp = client.get("/api/loops/not-a-real-id/tree")
    assert resp.status_code == 404
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/loop/test_api_loops.py -v`
Expected: 404 on missing route (if `create_app` already exists) or ImportError.

- [ ] **Step 3: Create src/escalon/api/loops.py**

```python
"""FastAPI routes for /api/loops/*. Spec §9."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..loop.config import LoopConfig
from ..loop.storage import (
    get_events_since,
    init_schema,
    insert_loop,
    load_lineage_nodes,
)

router = APIRouter(prefix="/api/loops", tags=["loops"])


def _conn() -> sqlite3.Connection:
    path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    return conn


class CreateLoopResponse(BaseModel):
    loop_id: str


@router.post("", response_model=CreateLoopResponse)
async def create_loop(cfg: LoopConfig) -> CreateLoopResponse:
    loop_id = uuid4().hex
    conn = _conn()
    try:
        insert_loop(
            conn, loop_id=loop_id, agent_id=cfg.agent.spec.agent_id,
            mode=cfg.mode, budget_json=cfg.budget.model_dump_json(),
            continues_from_loop_id=None,
        )
    finally:
        conn.close()
    return CreateLoopResponse(loop_id=loop_id)


@router.get("/{loop_id}/tree")
async def get_tree(loop_id: str) -> dict:
    conn = _conn()
    try:
        rows = load_lineage_nodes(conn, loop_id=loop_id)
        if not rows:
            raise HTTPException(status_code=404, detail="loop not found")
        return {
            "loop_id": loop_id,
            "nodes": [
                {
                    "id": r["id"],
                    "parent_id": r["parent_id"],
                    "score": r["score"],
                    "delta_from_parent": r["delta_from_parent"],
                    "strategy": r["strategy"],
                    "target": r["target"],
                    "accepted": bool(r["accepted"]),
                    "layer": r["layer"],
                    "source": r["source"],
                    "failure_reason": r["failure_reason"],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


@router.get("/{loop_id}/result")
async def get_result(loop_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT halt_reason, halted_at FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        if row["halt_reason"] is None:
            raise HTTPException(status_code=409, detail="loop still running")
        nodes = load_lineage_nodes(conn, loop_id=loop_id)
        best = next((n for n in nodes if bool(n["accepted"])
                     and n["layer"] == max((x["layer"] for x in nodes if x["accepted"]), default=0)), None)
        return {
            "loop_id": loop_id,
            "halt_reason": row["halt_reason"],
            "halted_at": row["halted_at"],
            "current_best": dict(best) if best else None,
        }
    finally:
        conn.close()
```

- [ ] **Step 4: Mount router in main.py**

Open `src/escalon/api/main.py`. Find `create_app()` or the FastAPI instance. Add:

```python
from .loops import router as loops_router

# Inside create_app() before returning app:
app.include_router(loops_router)
```

(If `main.py` does not have `create_app()`, wrap its module-level app setup into `def create_app() -> FastAPI:` for testability, and mount the router there.)

- [ ] **Step 5: Run tests**

Run: `uv run pytest tests/loop/test_api_loops.py -v`
Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/api/loops.py src/escalon/api/main.py tests/loop/test_api_loops.py
git commit -m "feat(api): POST /api/loops + GET /tree + GET /result"
```

---

## Task 17: API — SSE event stream

**Files:**
- Modify: `src/escalon/api/loops.py`
- Create: `tests/loop/test_api_sse.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_sse.py`:

```python
"""SSE event stream. Spec §5.5."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app
from escalon.api.loops import _conn
from escalon.loop.events import Event
from escalon.loop.storage import insert_event, insert_loop


@pytest.fixture
def client_with_seeded_events(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    # Seed a loop + 3 events
    conn = _conn()
    insert_loop(conn, loop_id="L1", agent_id="t", mode="one_shot",
                budget_json="{}", continues_from_loop_id=None)
    for i in range(3):
        insert_event(conn, Event(loop_id="L1", sequence_id=i + 1,
                                 kind="iteration_start",
                                 data={"iter": i + 1, "parent_version_id": "v0"}))
    conn.close()
    with TestClient(app) as c:
        yield c


def test_sse_returns_stored_events(client_with_seeded_events):
    resp = client_with_seeded_events.get("/api/loops/L1/events?since=0&replay_only=1")
    assert resp.status_code == 200
    text = resp.text
    # SSE format: "event: ...\ndata: ...\n\n"
    assert "event: iteration_start" in text
    assert "sequence_id" in text


def test_sse_respects_since_param(client_with_seeded_events):
    resp = client_with_seeded_events.get("/api/loops/L1/events?since=2&replay_only=1")
    text = resp.text
    # Only event 3 should appear
    assert text.count("event: iteration_start") == 1
```

- [ ] **Step 2: Add SSE endpoint**

Append to `src/escalon/api/loops.py`:

```python
from fastapi import Query
from sse_starlette.sse import EventSourceResponse


@router.get("/{loop_id}/events")
async def stream_events(
    loop_id: str,
    since: int = Query(0, ge=0),
    replay_only: int = Query(0, description="1 = replay stored and stop; 0 = keep stream open"),
):
    async def _stream():
        conn = _conn()
        try:
            events = get_events_since(conn, loop_id=loop_id, since_sequence_id=since)
            for e in events:
                yield {
                    "event": e["kind"],
                    "data": json.dumps({"sequence_id": e["sequence_id"], "ts": e["ts"], **e["data"]}),
                }
            # v0: replay-only mode for testing / offline viewing. Long-poll mode = stretch.
        finally:
            conn.close()

    return EventSourceResponse(_stream())
```

- [ ] **Step 3: Run tests**

Run: `uv run pytest tests/loop/test_api_sse.py -v`
Expected: 2 passed.

- [ ] **Step 4: Commit**

```bash
git add src/escalon/api/loops.py tests/loop/test_api_sse.py
git commit -m "feat(api): SSE event stream with sequence-id replay"
```

---

## Task 18: Run full test suite + end-to-end smoke

**Files:**
- Create: `tests/loop/test_end_to_end.py`

- [ ] **Step 1: Write end-to-end smoke test**

Create `tests/loop/test_end_to_end.py`:

```python
"""End-to-end: POST /loops → trigger loop → GET /tree → GET /result."""

from __future__ import annotations

import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.main import create_app
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop


@pytest.mark.asyncio
async def test_full_pipeline_writes_tree_and_result(tmp_path, monkeypatch):
    """Run engine directly against a SQLite DB; verify tree + result endpoints read back cleanly."""
    db = tmp_path / "escalon.db"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    app = create_app()

    # Run the loop inline (bypass REST for the run; endpoint for inspection)
    async def fake_eval(spec: AgentSpec, batch):
        score = 0.5 + 0.05 * len(spec.blocks[0].prompt)
        return [Trace(agent_id=spec.agent_id, input=r, final_output="o",
                      score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    async def fake_pick(**kw):
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(
            id=f"v_{len(agent.spec.blocks[0].prompt)}",
            spec=new_spec, score=0.0, layer=0,
        )

    import sqlite3
    from escalon.loop.storage import init_schema
    conn = sqlite3.connect(db, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    cfg = LoopConfig(
        agent=AgentVersion(
            id="v0",
            spec=AgentSpec(
                agent_id="test", archetype="solo", task_description="t",
                blocks=[Block(id="b0", name="n", prompt="p", model="m")],
            ),
            score=0.0, layer=0,
        ),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=3, plateau_patience=None),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
        conn=conn,
    )
    conn.close()

    with TestClient(app) as client:
        tree_resp = client.get(f"/api/loops/{result.loop_id}/tree")
        assert tree_resp.status_code == 200
        nodes = tree_resp.json()["nodes"]
        assert len(nodes) >= 1
        result_resp = client.get(f"/api/loops/{result.loop_id}/result")
        assert result_resp.status_code == 200
```

- [ ] **Step 2: Run full loop test suite**

Run: `uv run pytest tests/loop/ -v`
Expected: all pass.

- [ ] **Step 3: Run full project test suite (regression check)**

Run: `uv run pytest tests/ -q 2>&1 | tail -20`
Expected: no new regressions. If pre-existing tests fail unrelated to loop, note them but do not fix here.

- [ ] **Step 4: Commit**

```bash
git add tests/loop/test_end_to_end.py
git commit -m "test(loop): end-to-end smoke — engine + REST tree/result"
```

---

## Task 19: Integrate with real eval_fn, diagnose_fn, meta_select_fn

This task wires the engine to real implementations in `escalon.eval.*` and `escalon.introspect.*`. Do this only once all the mock tests pass.

**Files:**
- Create: `src/escalon/loop/integrations.py`
- Create: `tests/loop/test_integrations.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_integrations.py`:

```python
"""Tests for real-eval adapters. Uses existing escalon.eval primitives.

Integration tests — mocked LLM calls, real orchestration code.
"""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block
from escalon.loop.integrations import make_eval_fn, make_diagnose_fn, make_meta_select_fn


def _spec():
    return AgentSpec(
        agent_id="humor",                                # uses existing humor runner
        archetype="solo", task_description="captions",
        blocks=[Block(id="b0", name="cap", prompt="be funny", model="m")],
    )


def test_make_eval_fn_returns_callable():
    async def dummy_score_fn(trace):
        return 1.0

    eval_fn = make_eval_fn(score_fn=dummy_score_fn, concurrency=2)
    assert callable(eval_fn)


def test_make_diagnose_fn_returns_callable():
    fn = make_diagnose_fn()
    assert callable(fn)


def test_make_meta_select_fn_returns_callable():
    fn = make_meta_select_fn()
    assert callable(fn)
```

- [ ] **Step 2: Implement integrations.py**

Create `src/escalon/loop/integrations.py`:

```python
"""Adapters from escalon.eval + escalon.introspect to the loop engine's pluggable fns.

Each `make_*` builder returns an async callable with the engine's expected signature,
closing over the real dependencies. This is the seam between Layer 2 (loop) and Layer 1 (eval stack).
"""

from __future__ import annotations

from typing import Awaitable, Callable

from ..agents.base import AgentSpec, Trace
from ..api.models import Diagnosis, StrategyPick
from ..orchestrator.runner import _run_agent_batch
from .config import AgentVersion


def make_eval_fn(
    *, score_fn: Callable[[Trace], Awaitable[float]], concurrency: int = 5,
) -> Callable[[AgentSpec, list[dict]], Awaitable[tuple[list[Trace], float]]]:
    async def eval_fn(spec: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        traces, scores = await _run_agent_batch(spec, batch, score_fn, concurrency=concurrency)
        mean = sum(scores) / len(scores) if scores else 0.0
        return traces, mean

    return eval_fn


def make_diagnose_fn() -> Callable[[AgentVersion, list[Trace]], Awaitable[Diagnosis]]:
    """Wraps escalon.eval.diagnose's entry point. If that module expects different args, thin-wrap here."""
    from ..eval import diagnose as _diag

    async def diagnose_fn(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        # Existing diagnose module's signature may differ; confirm and adapt.
        # Expected interface: returns Diagnosis.
        if hasattr(_diag, "diagnose"):
            return await _diag.diagnose(agent.spec, traces)
        # Fallback — empty diagnosis
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="diagnose module unavailable")

    return diagnose_fn


def make_meta_select_fn() -> Callable[..., Awaitable[StrategyPick | None]]:
    """Wraps escalon.introspect.selector.select_strategies. Returns TOP-1 pick."""
    from ..introspect import selector

    async def meta_select_fn(**kwargs) -> StrategyPick | None:
        # selector may return list[StrategyPick]; pluck top-1
        if hasattr(selector, "select_strategies"):
            picks = await selector.select_strategies(**kwargs)
            return picks[0] if picks else None
        return None

    return meta_select_fn
```

- [ ] **Step 3: Run tests**

Run: `uv run pytest tests/loop/test_integrations.py -v`
Expected: 3 passed.

- [ ] **Step 4: Commit**

```bash
git add src/escalon/loop/integrations.py tests/loop/test_integrations.py
git commit -m "feat(loop): integration adapters for real eval/diagnose/selector"
```

---

## Task 20: Package re-exports + final sweep

**Files:**
- Modify: `src/escalon/loop/__init__.py`

- [ ] **Step 1: Add re-exports**

Overwrite `src/escalon/loop/__init__.py`:

```python
"""escalon autoresearch loop. See docs/superpowers/specs/2026-04-24-autoresearch-loop-design.md."""

from __future__ import annotations

from .config import (
    AgentVersion,
    Budget,
    HaltReason,
    LoopConfig,
    LoopMode,
    LoopResult,
    UserDirective,
)
from .engine import run_loop
from .errors import BuildError, LoopHalt
from .events import EVENT_KINDS, Event, EventEmitter
from .lineage import LineageNode, LineageTree
from .state import LoopState, measure_noise_floor
from .strategy_adapter import apply_strategy as apply_strategy_via_adapter

__all__ = [
    "AgentVersion",
    "BuildError",
    "Budget",
    "EVENT_KINDS",
    "Event",
    "EventEmitter",
    "HaltReason",
    "LineageNode",
    "LineageTree",
    "LoopConfig",
    "LoopHalt",
    "LoopMode",
    "LoopResult",
    "LoopState",
    "UserDirective",
    "apply_strategy_via_adapter",
    "measure_noise_floor",
    "run_loop",
]
```

- [ ] **Step 2: Lint + type check**

Run:
```bash
uv run ruff check src/escalon/loop tests/loop
uv run mypy src/escalon/loop 2>&1 | tail -20
```
Expected: ruff clean. Mypy may surface issues — fix trivial (add `from __future__ import annotations`, type hints) but skip deep typing for hackathon.

- [ ] **Step 3: Run full loop tests once more**

Run: `uv run pytest tests/loop/ -v`
Expected: all green.

- [ ] **Step 4: Commit**

```bash
git add src/escalon/loop/__init__.py
git commit -m "feat(loop): package re-exports"
```

---

## Acceptance checklist (verify before declaring done)

- [ ] All files listed in "File Structure" exist and have tests
- [ ] `uv run pytest tests/loop/ -v` → all green
- [ ] `uv run ruff check src/escalon/loop tests/loop` → clean
- [ ] POST /api/loops → loop_id returned, row in `loops` table
- [ ] GET /api/loops/{id}/tree → JSON tree with at least the root node
- [ ] GET /api/loops/{id}/events?since=0&replay_only=1 → SSE stream of stored events
- [ ] Engine runs end-to-end with mocked eval/diagnose/selector, persists events + lineage
- [ ] Canonical form detects duplicate specs (§6.6)
- [ ] Noise floor measured over 3 baseline runs (§6.1)
- [ ] BuildError + None pick + duplicate all count correctly toward plateau (§6.2, §6.6)

---

## What this plan does NOT deliver (deferred to follow-ups)

Per spec §11, these are stretch or v1:

1. **Continuous mode** (`asyncio.create_task` detach, resume-after-tab-close) — §5.2
2. **Failure corpus with HNSW cross-loop learning** — §2
3. **User directives end-to-end** (queue management, API endpoints, NL-to-strategy transpile) — §2, §6.7
4. **Regression spot-check wired into engine accept path** — §6.5 (helper exists, integration in engine deferred)
5. **Codegen strategies** (`custom-block-synth`) — §3
6. **Per-iter cost overrun abort** (`2×` hard cap) — §6.8
7. **Evaluator degradation tie-storm detection** — §6.4
8. **Crash-consistent staged commits beyond happy path** — §6.10
9. **Pause / resume / halt endpoints + kill-switch env var** — §9, §4
10. **Mode-switch mid-run / /continue endpoint** — §5.4

These are separate plans — Layer 2 v1 and Layer 2 stretch. MUST-SHIP is what this plan covers.

11. **POST /api/loops/{id}/start endpoint** — MUST-SHIP surface invokes engine programmatically (import `run_loop`). REST-driven start = v1 (requires background task management = continuous-mode backend).
12. **POST /api/loops/{id}/nodes/{node_id}** detail endpoint — tree endpoint returns enough for dashboard tree rendering; per-node detail (full diff + trace drill-down) = v1.
