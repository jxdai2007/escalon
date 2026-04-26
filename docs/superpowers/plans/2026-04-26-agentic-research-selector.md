# Agentic Research Selector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the fixed 5-strategy meta-selector with an always-on tool-using GPT-5.5 agent that searches papers, reflects on lineage, drills into council disagreement, composes new strategies, and accumulates a proposal library across iterations.

**Architecture:** A new `agentic_select_strategies()` function runs an OpenAI tool-calling loop with a 10-step budget. Tools are split into search (key-gated, soft-fallback), reflection (always-on), and output (always-on, includes validation). A new SQLite-backed `ProposalLibrary` carries composed strategies across iters. Frontend `RunViewer` swaps to the already-built redesigned components and renders the existing event types in `ResearchNotesRail` plus one new `selector_thought` event.

**Tech Stack:** Python 3.13 backend (FastAPI, sqlite3, OpenAI SDK against OpenRouter), TypeScript/React frontend (Vite, react-router-dom, TanStack Query). Tests via pytest (backend) + node:test (frontend logic).

**Spec:** `docs/superpowers/specs/2026-04-26-agentic-research-selector-design.md`

---

## File Structure

### New backend files

| File | Responsibility |
|---|---|
| `src/escalon/loop/proposal_library.py` | SQLite CRUD for the per-loop proposal store; helper to render proposals as JSON for the read-tool. |
| `src/escalon/introspect/agent_tools.py` | OpenAI-spec tool definitions + dispatcher; key-gating logic; emits per-call events. |
| `src/escalon/introspect/agentic_selector.py` | Tool-loop driver: prepares context, manages step budget, handles Q8-B coercion, returns `SelectStrategiesResponse`. |

### New backend tests

| File | Coverage |
|---|---|
| `tests/loop/test_proposal_library.py` | CRUD, idempotency, win/pick counters. |
| `tests/introspect/test_agent_tools.py` | Tool dispatch, validation, key-gated registration. |
| `tests/introspect/test_agentic_selector.py` | Mocked LLM tool sequence, step-budget exhaustion, fallback path. |
| `tests/integrations/test_agentic_selector_smoke.py` | End-to-end with real LLM (slow, opt-in). |

### Modified backend files

| File | Change |
|---|---|
| `src/escalon/loop/storage.py` | Add `proposal_library` table to `init_schema`; add `iter_research_trace_json` to iteration table. |
| `src/escalon/api/models.py` | Add `CouncilDisagreement`, `CriterionDisagreement`, extend `Diagnosis`. |
| `src/escalon/eval/diagnose.py` | Populate `Diagnosis.council_disagreement` from existing council outputs. |
| `src/escalon/loop/events.py` | Add `selector_thought`, `step_budget_exceeded` to `Event.kind` literal. |
| `src/escalon/eval/client.py` | Add `LLMClient.complete_with_tools()` returning either text or tool_calls. |
| `src/escalon/loop/real_pipeline.py` | Replace `real_meta_select_fn` body to call `agentic_select_strategies`. |

### New frontend files

| File | Responsibility |
|---|---|
| `escalon-web/src/components/viewer/research/SelectorThoughtCard.tsx` | Renders `selector_thought` event payloads. |

### Modified frontend files

| File | Change |
|---|---|
| `escalon-web/src/lib/types.ts` | Extend `EventKind` union; add `SelectorThoughtPayload`. |
| `escalon-web/src/components/viewer/ResearchNotesRail.tsx` | Render `SelectorThoughtCard` between reflections and proposals. |
| `escalon-web/src/components/viewer/EventTicker.tsx` | Add glyph entries for `selector_thought`, `step_budget_exceeded`. |
| `escalon-web/src/routes/RunViewer.tsx` | Replace `MetricsBanner`/`LiveCanvas`/`LineageTree` with `MetricsBoard`/`PipelineProgress`/`LineageTreeLive`/`EventTicker`. |

---

## Task list

The plan is ordered for incremental commits where each task leaves the codebase in a working state. Some tasks are independent (e.g., council disagreement vs frontend swap) and can be parallelized when using subagent-driven mode.

---

### Task 1: Storage — `proposal_library` table

**Files:**
- Modify: `src/escalon/loop/storage.py`
- Test: `tests/loop/test_proposal_library_schema.py` (NEW)

- [ ] **Step 1.1: Write failing test**

Create `tests/loop/test_proposal_library_schema.py`:

```python
"""Schema test for proposal_library table (Task 1)."""
from __future__ import annotations

import sqlite3

from escalon.loop.storage import init_schema


def test_proposal_library_table_exists(tmp_path):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='proposal_library'"
    ).fetchone()
    assert row is not None, "proposal_library table missing"

    cols = {c["name"]: c for c in conn.execute("PRAGMA table_info(proposal_library)").fetchall()}
    expected = {"loop_id", "name", "description", "plan_json", "source_urls_json",
                "rationale", "created_at", "pick_count", "win_count"}
    assert expected.issubset(cols.keys()), f"missing cols: {expected - cols.keys()}"

    # PRIMARY KEY (loop_id, name)
    pk_cols = [c["name"] for c in cols.values() if c["pk"]]
    assert set(pk_cols) == {"loop_id", "name"}, f"primary key wrong: {pk_cols}"
```

- [ ] **Step 1.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_proposal_library_schema.py -v`

Expected: FAIL — "proposal_library table missing"

- [ ] **Step 1.3: Add the schema migration**

Open `src/escalon/loop/storage.py`. Find the `init_schema` function (search for `def init_schema`). At the END of that function (just before the function returns or ends), add the following block. Place it grouped with other `CREATE TABLE` statements:

```python
    conn.execute("""
        CREATE TABLE IF NOT EXISTS proposal_library (
            loop_id           TEXT NOT NULL,
            name              TEXT NOT NULL,
            description       TEXT,
            plan_json         TEXT NOT NULL,
            source_urls_json  TEXT,
            rationale         TEXT,
            created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            pick_count        INTEGER NOT NULL DEFAULT 0,
            win_count         INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (loop_id, name)
        )
    """)
```

- [ ] **Step 1.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_proposal_library_schema.py -v`

Expected: PASS

- [ ] **Step 1.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/loop/storage.py tests/loop/test_proposal_library_schema.py
git commit -m "feat(storage): add proposal_library table for cross-iter strategy memory"
```

---

### Task 2: Storage — `iter_research_trace_json` column on iteration table

**Files:**
- Modify: `src/escalon/loop/storage.py`
- Test: `tests/loop/test_iter_research_trace.py` (NEW)

- [ ] **Step 2.1: Identify the iteration table**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -n 'iterations\|iteration_record\|CREATE TABLE.*iter' src/escalon/loop/storage.py | head -20`

Expected output: shows the iteration-table CREATE TABLE statement (likely named `iterations` or `loop_iterations`). Note the exact table name for use below. For the rest of this task, refer to the table as `<ITER_TABLE>` and substitute the actual name.

- [ ] **Step 2.2: Write failing test**

Create `tests/loop/test_iter_research_trace.py`. Replace `<ITER_TABLE>` with the table name from step 2.1:

```python
"""Schema test for iter_research_trace_json column (Task 2)."""
from __future__ import annotations

import sqlite3

from escalon.loop.storage import init_schema


def test_iter_research_trace_column_exists(tmp_path):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    cols = {c["name"] for c in conn.execute("PRAGMA table_info(<ITER_TABLE>)").fetchall()}
    assert "iter_research_trace_json" in cols, f"column missing; existing: {cols}"
    assert "selector_steps_used" in cols
    assert "selector_tools_called_json" in cols
```

- [ ] **Step 2.3: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_iter_research_trace.py -v`

Expected: FAIL — "column missing"

- [ ] **Step 2.4: Add the columns via ALTER TABLE migration**

In `src/escalon/loop/storage.py`, find `init_schema`. Either:
(a) If the iteration table CREATE TABLE statement is in `init_schema`, add the three columns to that CREATE TABLE statement directly
(b) Otherwise, add separate ALTER TABLE migrations after the CREATE TABLE block:

```python
    # Idempotent column additions for telemetry (Task 2).
    for col, ddl in [
        ("iter_research_trace_json", "TEXT"),
        ("selector_steps_used", "INTEGER"),
        ("selector_tools_called_json", "TEXT"),
    ]:
        try:
            conn.execute(f"ALTER TABLE <ITER_TABLE> ADD COLUMN {col} {ddl}")
        except sqlite3.OperationalError as e:
            if "duplicate column" not in str(e).lower():
                raise
```

Replace `<ITER_TABLE>` with the actual table name from step 2.1. The try/except is necessary because `ALTER TABLE ADD COLUMN` is not idempotent in SQLite.

- [ ] **Step 2.5: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_iter_research_trace.py -v`

Expected: PASS

- [ ] **Step 2.6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/loop/storage.py tests/loop/test_iter_research_trace.py
git commit -m "feat(storage): add per-iter telemetry columns for agentic selector"
```

---

### Task 3: Add `CouncilDisagreement` and `CriterionDisagreement` models

**Files:**
- Modify: `src/escalon/api/models.py`
- Test: `tests/api/test_council_disagreement_model.py` (NEW)

- [ ] **Step 3.1: Write failing test**

Create `tests/api/test_council_disagreement_model.py`:

```python
"""Pydantic schema test for council disagreement (Task 3)."""
from __future__ import annotations

from escalon.api.models import (
    CouncilDisagreement,
    CriterionDisagreement,
    Diagnosis,
)


def test_criterion_disagreement_shape():
    cd = CriterionDisagreement(
        criterion="humor",
        persona_split={"snark": 4.2, "literal": 1.8},
        delta=2.4,
    )
    assert cd.criterion == "humor"
    assert cd.persona_split == {"snark": 4.2, "literal": 1.8}
    assert cd.delta == 2.4


def test_council_disagreement_shape():
    cd = CouncilDisagreement(
        confidence_interval=(0.6, 0.8),
        top_disagreements=[
            CriterionDisagreement(criterion="humor", persona_split={"a": 4.0, "b": 2.0}, delta=2.0),
        ],
        summary="snark loved it (4.0), literal hated it (2.0)",
    )
    assert cd.confidence_interval == (0.6, 0.8)
    assert len(cd.top_disagreements) == 1
    assert cd.summary.startswith("snark loved")


def test_diagnosis_council_disagreement_optional():
    # default None — back-compat with existing callers
    d = Diagnosis(failure_modes=[], block_blame=[], root_cause="x")
    assert d.council_disagreement is None

    cd = CouncilDisagreement(
        confidence_interval=(0.5, 0.7), top_disagreements=[], summary="ok",
    )
    d2 = Diagnosis(failure_modes=[], block_blame=[], root_cause="x", council_disagreement=cd)
    assert d2.council_disagreement is cd
```

- [ ] **Step 3.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/api/test_council_disagreement_model.py -v`

Expected: FAIL — `ImportError: cannot import name 'CouncilDisagreement'`

- [ ] **Step 3.3: Add the new models**

Open `src/escalon/api/models.py`. Find the `class Diagnosis` definition. ABOVE that class, add:

```python
class CriterionDisagreement(BaseModel):
    """Per-criterion split when council personas disagree."""
    criterion: str
    persona_split: dict[str, float]  # persona_name -> mean score on this criterion
    delta: float                     # max - min across personas


class CouncilDisagreement(BaseModel):
    """Summary of council disagreement on a variant. Spec §Q7."""
    confidence_interval: tuple[float, float]  # 95% CI of overall variant score
    top_disagreements: list[CriterionDisagreement]  # up to 3, sorted by delta desc
    summary: str  # short human-readable summary
```

Then in the existing `class Diagnosis(BaseModel):` body, ADD this field at the end:

```python
    council_disagreement: CouncilDisagreement | None = None
```

- [ ] **Step 3.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/api/test_council_disagreement_model.py -v`

Expected: PASS

- [ ] **Step 3.5: Run existing tests to verify back-compat**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_api_loops.py tests/test_introspector.py -q`

Expected: all pass — adding optional field shouldn't break anything.

- [ ] **Step 3.6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/api/models.py tests/api/test_council_disagreement_model.py
git commit -m "feat(api): add CouncilDisagreement model + Diagnosis.council_disagreement field"
```

---

### Task 4: Compute `council_disagreement` in diagnose.py

**Files:**
- Modify: `src/escalon/eval/diagnose.py`
- Test: `tests/eval/test_diagnose_council_disagreement.py` (NEW)

- [ ] **Step 4.1: Identify the council scoring data shape**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -n 'per_persona_means\|per_model_means\|per_criterion' src/escalon/eval/council.py src/escalon/eval/diagnose.py 2>/dev/null | head -20`

Expected: shows where `per_persona_means` / `per_model_means` are produced and consumed. Note the data shape (council outputs a dict like `{"per_persona_means": {...}, "per_model_means": {...}, "per_criterion_per_persona": {criterion: {persona: score}}}` — verify the actual key names and adjust the rest of this task accordingly).

- [ ] **Step 4.2: Write failing test**

Create `tests/eval/test_diagnose_council_disagreement.py`:

```python
"""Test that diagnose() populates Diagnosis.council_disagreement (Task 4)."""
from __future__ import annotations

import pytest

from escalon.api.models import Diagnosis
from escalon.eval.diagnose import compute_council_disagreement


def test_compute_council_disagreement_basic():
    """Given per-criterion-per-persona scores, computes top disagreements + summary."""
    per_criterion_per_persona = {
        "humor":       {"snark": 4.2, "literal": 1.8, "deadpan": 3.0},  # delta 2.4 — biggest
        "originality": {"snark": 3.5, "literal": 3.2, "deadpan": 3.4},  # delta 0.3
        "appropriate": {"snark": 4.0, "literal": 4.1, "deadpan": 3.9},  # delta 0.2
    }
    overall_scores = [0.65, 0.75, 0.70]  # samples for CI
    cd = compute_council_disagreement(
        per_criterion_per_persona=per_criterion_per_persona,
        overall_scores=overall_scores,
    )
    assert cd is not None
    # Top disagreement is humor with delta 2.4
    assert cd.top_disagreements[0].criterion == "humor"
    assert cd.top_disagreements[0].delta == pytest.approx(2.4)
    # Summary mentions humor
    assert "humor" in cd.summary.lower()
    # CI bounds are reasonable
    lo, hi = cd.confidence_interval
    assert lo <= 0.70 <= hi
    assert lo < hi


def test_compute_council_disagreement_empty():
    """Empty council output → returns None."""
    cd = compute_council_disagreement(per_criterion_per_persona={}, overall_scores=[])
    assert cd is None


def test_compute_council_disagreement_at_most_3():
    """Limits top_disagreements to 3."""
    pcpp = {
        f"crit{i}": {"a": float(i), "b": 0.0}
        for i in range(5)
    }
    cd = compute_council_disagreement(per_criterion_per_persona=pcpp, overall_scores=[0.5])
    assert cd is not None
    assert len(cd.top_disagreements) <= 3
```

- [ ] **Step 4.3: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/eval/test_diagnose_council_disagreement.py -v`

Expected: FAIL — `ImportError: cannot import name 'compute_council_disagreement'`

- [ ] **Step 4.4: Implement the function**

Open `src/escalon/eval/diagnose.py`. Add this NEW function at module level (place after imports, before the existing `diagnose` / class definitions):

```python
def compute_council_disagreement(
    *,
    per_criterion_per_persona: dict[str, dict[str, float]],
    overall_scores: list[float],
) -> "CouncilDisagreement | None":
    """Compute the top-3 per-criterion disagreements + 95% CI of overall score.

    Args:
        per_criterion_per_persona: maps criterion_name -> {persona_name: mean_score}
        overall_scores: sample of overall variant scores for CI computation

    Returns None if inputs are empty.
    """
    from ..api.models import CouncilDisagreement, CriterionDisagreement
    import statistics

    if not per_criterion_per_persona or not overall_scores:
        return None

    # Per-criterion deltas
    per_crit: list[CriterionDisagreement] = []
    for crit, splits in per_criterion_per_persona.items():
        if not splits:
            continue
        vals = list(splits.values())
        delta = max(vals) - min(vals)
        per_crit.append(CriterionDisagreement(
            criterion=crit, persona_split=dict(splits), delta=delta,
        ))

    per_crit.sort(key=lambda x: x.delta, reverse=True)
    top = per_crit[:3]

    # 95% CI from overall scores. Use t-distribution approx via stdev.
    if len(overall_scores) >= 2:
        mean = statistics.fmean(overall_scores)
        stdev = statistics.stdev(overall_scores)
        # 95% CI ≈ mean ± 1.96 * stdev/sqrt(n)
        margin = 1.96 * stdev / (len(overall_scores) ** 0.5)
        ci = (round(mean - margin, 4), round(mean + margin, 4))
    else:
        s = overall_scores[0]
        ci = (s, s)

    # One-line summary
    if top:
        first = top[0]
        sorted_personas = sorted(first.persona_split.items(), key=lambda kv: kv[1], reverse=True)
        hi_name, hi_score = sorted_personas[0]
        lo_name, lo_score = sorted_personas[-1]
        summary = (
            f"council split on {first.criterion}: "
            f"{hi_name} liked it ({hi_score:.1f}), "
            f"{lo_name} did not ({lo_score:.1f})"
        )
    else:
        summary = "council unanimous"

    return CouncilDisagreement(
        confidence_interval=ci,
        top_disagreements=top,
        summary=summary,
    )
```

- [ ] **Step 4.5: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/eval/test_diagnose_council_disagreement.py -v`

Expected: PASS (all 3 tests).

- [ ] **Step 4.6: Wire `compute_council_disagreement` into the diagnose call site**

In `src/escalon/eval/diagnose.py`, find where `Diagnosis(...)` is constructed and returned (search `return Diagnosis` or `Diagnosis(...)`). Locate the actual diagnose function that the engine calls. There may be multiple — find the one that takes the council output as an argument or calls the council. If it has access to the council output dict, populate `council_disagreement` on the returned Diagnosis:

```python
    # NEW: populate council_disagreement from council output (Task 4).
    council_disagreement = None
    if council_output is not None:
        council_disagreement = compute_council_disagreement(
            per_criterion_per_persona=council_output.get("per_criterion_per_persona", {}),
            overall_scores=council_output.get("sample_scores", []),
        )

    return Diagnosis(
        failure_modes=failure_modes,
        block_blame=block_blame,
        root_cause=root_cause,
        council_disagreement=council_disagreement,  # NEW
    )
```

If the diagnose function doesn't currently receive the council output: add an optional parameter `council_output: dict | None = None` to its signature and let callers pass it. Update no callers in this task — Task 12 will wire it through.

- [ ] **Step 4.7: Run existing diagnose tests**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/eval/ -q`

Expected: all pass.

- [ ] **Step 4.8: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/eval/diagnose.py tests/eval/test_diagnose_council_disagreement.py
git commit -m "feat(diagnose): compute council disagreement summary + 95% CI"
```

---

### Task 5: Add new event kinds (`selector_thought`, `step_budget_exceeded`)

**Files:**
- Modify: `src/escalon/loop/events.py`
- Test: `tests/loop/test_event_kinds.py` (NEW or APPEND if exists)

- [ ] **Step 5.1: Identify the EventKind literal**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -n 'EventKind\|kind:.*Literal\|class Event\b' src/escalon/loop/events.py | head -10`

Expected: shows the `class Event` definition with a `kind: Literal[...]` field listing the allowed event kinds.

- [ ] **Step 5.2: Write failing test**

Create `tests/loop/test_event_kinds.py` (or append if it already exists):

```python
"""Test new event kinds for agentic selector (Task 5)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from escalon.loop.events import Event


def test_selector_thought_kind_accepted():
    e = Event(
        sequence_id=1,
        ts="2026-04-26T12:00:00Z",
        kind="selector_thought",
        data={"iter_n": 1, "step": 3, "content": "Looking up..."},
    )
    assert e.kind == "selector_thought"


def test_step_budget_exceeded_kind_accepted():
    e = Event(
        sequence_id=2,
        ts="2026-04-26T12:00:01Z",
        kind="step_budget_exceeded",
        data={"iter_n": 1, "steps_used": 10},
    )
    assert e.kind == "step_budget_exceeded"


def test_unknown_kind_rejected():
    with pytest.raises(ValidationError):
        Event(
            sequence_id=3, ts="2026-04-26T12:00:02Z",
            kind="totally_made_up", data={},
        )
```

- [ ] **Step 5.3: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_event_kinds.py -v`

Expected: 2 tests FAIL with `ValidationError` (selector_thought and step_budget_exceeded not in literal); 1 PASS (unknown kind rejection).

- [ ] **Step 5.4: Extend the EventKind literal**

In `src/escalon/loop/events.py`, find the `kind: Literal[...]` line on `class Event`. Add `"selector_thought"` and `"step_budget_exceeded"` to the literal tuple. For example, if the existing line is:

```python
    kind: Literal["baseline_scored", "iteration_start", ..., "rubric_evolved"]
```

Change it to include the new kinds (preserve all existing kinds; just add two):

```python
    kind: Literal[
        "baseline_scored", "iteration_start", "diagnosis_done", "strategy_picked",
        "strategy_proposed", "variant_built", "variant_scored", "variant_accepted",
        "variant_rejected", "regression_detected", "failure_logged",
        "reflection_emitted", "layer_advanced", "discovery_started",
        "discovery_finding", "discovery_completed", "rubric_evolved",
        "selector_thought",          # NEW (Task 5)
        "step_budget_exceeded",      # NEW (Task 5)
    ]
```

Note: keep all existing literals exactly as they were. The two new entries are the only additions.

- [ ] **Step 5.5: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_event_kinds.py -v`

Expected: all 3 PASS.

- [ ] **Step 5.6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/loop/events.py tests/loop/test_event_kinds.py
git commit -m "feat(events): add selector_thought + step_budget_exceeded event kinds"
```

---

### Task 6: Frontend types — `EventKind` union + `SelectorThoughtPayload`

**Files:**
- Modify: `escalon-web/src/lib/types.ts`
- Test: typecheck via `tsc --noEmit`

- [ ] **Step 6.1: Read the current EventKind union**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && grep -A 30 'export type EventKind' src/lib/types.ts | head -40`

Expected: shows the existing union with all event kinds. Note the format (each `| "kind"` on its own line vs single-line).

- [ ] **Step 6.2: Add new event kinds and payload type**

In `escalon-web/src/lib/types.ts`, find `export type EventKind =` and add two new union members. Find any existing `*Payload` type definitions (e.g., `ReflectionNotePayload`, `DiscoveryFindingPayload`). At the same level, ADD:

```typescript
// New event-kind payloads (Task 6)
export interface SelectorThoughtPayload {
  iter_n: number;
  step: number;        // step within the iter's tool budget (1-10)
  content: string;     // GPT-5.5's free-form text between tool calls
}

export interface StepBudgetExceededPayload {
  iter_n: number;
  steps_used: number;
}
```

Then extend the `EventKind` union. Find the existing line(s) and ADD the two new kinds (preserve all existing entries):

```typescript
export type EventKind =
  | "baseline_scored"
  | "iteration_start"
  | "diagnosis_done"
  | "strategy_picked"
  | "strategy_proposed"
  | "variant_built"
  | "variant_scored"
  | "variant_accepted"
  | "variant_rejected"
  | "regression_detected"
  | "failure_logged"
  | "reflection_emitted"
  | "layer_advanced"
  | "discovery_started"
  | "discovery_finding"
  | "discovery_completed"
  | "rubric_evolved"
  | "selector_thought"          // NEW (Task 6)
  | "step_budget_exceeded";     // NEW (Task 6)
```

Match the user's existing format (one per line vs single line). If existing kinds are listed differently from above, preserve their format and just add the two new ones at the end.

- [ ] **Step 6.3: Verify typecheck passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx --yes tsc --noEmit`

Expected: exit 0, no output.

- [ ] **Step 6.4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add escalon-web/src/lib/types.ts
git commit -m "feat(types): EventKind selector_thought + step_budget_exceeded + payload types"
```

---

### Task 7: ProposalLibrary CRUD module

**Files:**
- Create: `src/escalon/loop/proposal_library.py`
- Test: `tests/loop/test_proposal_library.py` (NEW)

- [ ] **Step 7.1: Write failing test**

Create `tests/loop/test_proposal_library.py`:

```python
"""ProposalLibrary CRUD tests (Task 7)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from escalon.loop.proposal_library import (
    ProposalLibrary,
    ProposalRecord,
)
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "test.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_register_and_list(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(
        name="verify_then_refine",
        description="critic + refine",
        plan=[
            {"strategy": "critic-insert", "target": "block_0", "hyperparams": {}},
            {"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"max_iters": 2}},
        ],
        source_urls=["https://arxiv.org/abs/2310.04408"],
        rationale="inspired by RECOMP",
    )
    records = lib.list()
    assert len(records) == 1
    r = records[0]
    assert r.name == "verify_then_refine"
    assert r.pick_count == 0
    assert r.win_count == 0
    assert len(r.plan) == 2
    assert r.plan[0]["strategy"] == "critic-insert"


def test_register_idempotent_on_name(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(name="x", description="v1", plan=[], source_urls=[], rationale="a")
    # Re-register same name with different content — keeps original (idempotent)
    lib.register(name="x", description="v2", plan=[], source_urls=[], rationale="b")
    records = lib.list()
    assert len(records) == 1
    assert records[0].description == "v1"  # original retained


def test_register_isolated_per_loop(conn):
    lib_a = ProposalLibrary(conn=conn, loop_id="loop_a")
    lib_b = ProposalLibrary(conn=conn, loop_id="loop_b")
    lib_a.register(name="x", description="a", plan=[], source_urls=[], rationale="r")
    assert len(lib_a.list()) == 1
    assert len(lib_b.list()) == 0


def test_bump_pick_and_win(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(name="x", description="d", plan=[], source_urls=[], rationale="r")
    lib.bump_pick("x")
    lib.bump_pick("x")
    lib.bump_win("x")
    rec = lib.list()[0]
    assert rec.pick_count == 2
    assert rec.win_count == 1


def test_bump_unknown_name_raises(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    with pytest.raises(KeyError):
        lib.bump_pick("does-not-exist")
```

- [ ] **Step 7.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_proposal_library.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'escalon.loop.proposal_library'`

- [ ] **Step 7.3: Implement the module**

Create `src/escalon/loop/proposal_library.py`:

```python
"""Per-loop proposal library — composed strategies discovered by the agentic selector.

Persisted in the proposal_library SQLite table (see storage.py). Scope is per-loop_id;
records do not bleed across loops.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass


@dataclass
class ProposalRecord:
    """One composed-strategy proposal stored for a loop."""
    name: str
    description: str
    plan: list[dict]
    source_urls: list[str]
    rationale: str
    pick_count: int
    win_count: int


class ProposalLibrary:
    """CRUD for per-loop composed strategies. All ops scoped by loop_id."""

    def __init__(self, *, conn: sqlite3.Connection, loop_id: str) -> None:
        self._conn = conn
        self._loop_id = loop_id

    def register(
        self,
        *,
        name: str,
        description: str,
        plan: list[dict],
        source_urls: list[str],
        rationale: str,
    ) -> None:
        """Insert if absent. Idempotent: existing record is NOT overwritten."""
        self._conn.execute(
            """
            INSERT OR IGNORE INTO proposal_library
              (loop_id, name, description, plan_json, source_urls_json, rationale)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                self._loop_id, name, description,
                json.dumps(plan), json.dumps(source_urls), rationale,
            ),
        )

    def list(self) -> list[ProposalRecord]:
        """Return all proposals for this loop, in insertion order."""
        rows = self._conn.execute(
            """
            SELECT name, description, plan_json, source_urls_json, rationale,
                   pick_count, win_count
            FROM proposal_library
            WHERE loop_id = ?
            ORDER BY created_at ASC
            """,
            (self._loop_id,),
        ).fetchall()
        return [
            ProposalRecord(
                name=r["name"],
                description=r["description"] or "",
                plan=json.loads(r["plan_json"]),
                source_urls=json.loads(r["source_urls_json"] or "[]"),
                rationale=r["rationale"] or "",
                pick_count=r["pick_count"],
                win_count=r["win_count"],
            )
            for r in rows
        ]

    def bump_pick(self, name: str) -> None:
        cur = self._conn.execute(
            "UPDATE proposal_library SET pick_count = pick_count + 1 "
            "WHERE loop_id = ? AND name = ?",
            (self._loop_id, name),
        )
        if cur.rowcount == 0:
            raise KeyError(f"proposal {name!r} not in library for loop {self._loop_id!r}")

    def bump_win(self, name: str) -> None:
        cur = self._conn.execute(
            "UPDATE proposal_library SET win_count = win_count + 1 "
            "WHERE loop_id = ? AND name = ?",
            (self._loop_id, name),
        )
        if cur.rowcount == 0:
            raise KeyError(f"proposal {name!r} not in library for loop {self._loop_id!r}")
```

- [ ] **Step 7.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_proposal_library.py -v`

Expected: all 5 PASS.

- [ ] **Step 7.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/loop/proposal_library.py tests/loop/test_proposal_library.py
git commit -m "feat(loop): ProposalLibrary CRUD for cross-iter composed strategies"
```

---

### Task 8: `LLMClient.complete_with_tools()` method

**Files:**
- Modify: `src/escalon/eval/client.py`
- Test: `tests/eval/test_client_tool_calls.py` (NEW)

- [ ] **Step 8.1: Write failing test**

Create `tests/eval/test_client_tool_calls.py`:

```python
"""LLMClient.complete_with_tools() shape test (Task 8)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from escalon.eval.client import LLMClient, ToolCall, ToolCallResult


@pytest.mark.asyncio
async def test_complete_with_tools_returns_text_when_no_tool_call():
    """When the model emits text instead of a tool call, content is returned."""
    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock()]
    fake_resp.choices[0].message.content = "Hello"
    fake_resp.choices[0].message.tool_calls = None
    fake_resp.usage = MagicMock(prompt_tokens=10, completion_tokens=5)
    fake_resp.usage.completion_tokens_details = None

    client = LLMClient()
    with patch.object(client, "_raw_call", AsyncMock(return_value=fake_resp)):
        result = await client.complete_with_tools(
            "openrouter/openai/gpt-5.5",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
        )
    assert isinstance(result, ToolCallResult)
    assert result.content == "Hello"
    assert result.tool_calls == []


@pytest.mark.asyncio
async def test_complete_with_tools_returns_tool_calls():
    """When the model emits tool_calls, they are parsed into ToolCall objects."""
    tc_msg = MagicMock()
    tc_msg.id = "call_1"
    tc_msg.function.name = "web_search"
    tc_msg.function.arguments = '{"query": "self-refine humor"}'
    tc_msg.type = "function"

    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock()]
    fake_resp.choices[0].message.content = None
    fake_resp.choices[0].message.tool_calls = [tc_msg]
    fake_resp.usage = MagicMock(prompt_tokens=10, completion_tokens=20)
    fake_resp.usage.completion_tokens_details = None

    client = LLMClient()
    with patch.object(client, "_raw_call", AsyncMock(return_value=fake_resp)):
        result = await client.complete_with_tools(
            "openrouter/openai/gpt-5.5",
            messages=[{"role": "user", "content": "find papers"}],
            tools=[{"type": "function", "function": {
                "name": "web_search", "description": "search",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}
            }}],
        )
    assert result.content is None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].id == "call_1"
    assert result.tool_calls[0].name == "web_search"
    assert result.tool_calls[0].arguments == {"query": "self-refine humor"}
```

- [ ] **Step 8.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/eval/test_client_tool_calls.py -v`

Expected: FAIL — `ImportError: cannot import name 'ToolCall'` or similar.

- [ ] **Step 8.3: Implement `complete_with_tools` and supporting types**

Open `src/escalon/eval/client.py`. Near the top, after the existing dataclass `ChatResult`, ADD:

```python
@dataclass
class ToolCall:
    """A single tool call requested by the model."""
    id: str
    name: str
    arguments: dict


@dataclass
class ToolCallResult:
    """Result of a tool-calling chat completion: either text content or tool calls.

    `content` is None when the model emitted tool calls (and vice versa).
    """
    content: str | None
    tool_calls: list[ToolCall]
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
```

Then, INSIDE `class LLMClient`, ADD this NEW method (place after `complete()`):

```python
    async def complete_with_tools(
        self,
        model: ModelSpec | str,
        messages: list[dict],
        *,
        tools: list[dict],
        tool_choice: str | dict = "auto",
        max_tokens: int = 4000,
        temperature: float = 0.0,
        system: str | None = None,
    ) -> ToolCallResult:
        """Tool-using chat completion. Returns either content text OR tool_calls.

        OpenAI/OpenRouter tool-calling spec. Reasoning_effort=high is auto-applied
        for gpt-5* models per the existing _openai_raw wiring.
        """
        import json as _json

        async with self._sem:
            for attempt in range(self._retry_max):
                try:
                    m = model if isinstance(model, ModelSpec) else ModelSpec.parse(model)
                    if m.provider == "anthropic":
                        # Tool calling is OpenAI-shaped here; route only via openrouter/openai/gemini
                        raise OpenRouterError(
                            "complete_with_tools requires an OpenAI-compatible provider"
                        )

                    client = self._openai_client(m.provider)
                    msgs = list(messages)
                    if system:
                        msgs = [{"role": "system", "content": system}, *msgs]

                    kwargs: dict = {
                        "model": m.model,
                        "messages": msgs,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "tools": tools,
                        "tool_choice": tool_choice if tools else "none",
                    }
                    if "gpt-5" in m.model:
                        kwargs["extra_body"] = {"reasoning": {"effort": "high"}}

                    resp = await client.chat.completions.create(**kwargs)

                    msg = resp.choices[0].message
                    raw_calls = getattr(msg, "tool_calls", None) or []
                    parsed_calls: list[ToolCall] = []
                    for tc in raw_calls:
                        try:
                            args = _json.loads(tc.function.arguments) if tc.function.arguments else {}
                        except Exception:
                            args = {}
                        parsed_calls.append(ToolCall(
                            id=tc.id, name=tc.function.name, arguments=args,
                        ))

                    u = getattr(resp, "usage", None)
                    tokens_in = getattr(u, "prompt_tokens", 0) if u else 0
                    tokens_out = getattr(u, "completion_tokens", 0) if u else 0
                    reasoning_tokens = _extract_reasoning_tokens(u)

                    self._cost_meter.record(
                        provider=str(model), tokens_in=int(tokens_in), tokens_out=int(tokens_out),
                    )

                    return ToolCallResult(
                        content=msg.content,
                        tool_calls=parsed_calls,
                        tokens_in=int(tokens_in),
                        tokens_out=int(tokens_out),
                        reasoning_tokens=reasoning_tokens,
                    )
                except self._rate_limit_exc_types:
                    if attempt == self._retry_max - 1:
                        raise
                    await asyncio.sleep(2**attempt)
        raise RuntimeError("complete_with_tools() exhausted retries without returning")
```

Update the file's `__all__` if one exists to include `ToolCall`, `ToolCallResult`. If no `__all__`, skip.

- [ ] **Step 8.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/eval/test_client_tool_calls.py -v`

Expected: both tests PASS.

- [ ] **Step 8.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/eval/client.py tests/eval/test_client_tool_calls.py
git commit -m "feat(client): LLMClient.complete_with_tools() for OpenAI tool-calling"
```

---

### Task 9: Agent tools — search tools (key-gated, soft fallback)

**Files:**
- Create: `src/escalon/introspect/agent_tools.py`
- Test: `tests/introspect/test_agent_tools_search.py` (NEW)

- [ ] **Step 9.1: Write failing test**

Create `tests/introspect/test_agent_tools_search.py`:

```python
"""Search-tool registration + dispatch (Task 9)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from escalon.introspect.agent_tools import build_tool_registry, dispatch_tool


@pytest.mark.asyncio
async def test_arxiv_always_registered():
    reg = build_tool_registry(env={})  # no keys
    assert "arxiv_search" in reg.tool_definitions_by_name()


@pytest.mark.asyncio
async def test_web_search_gated_by_brave_key():
    reg_no_key = build_tool_registry(env={})
    assert "web_search" not in reg_no_key.tool_definitions_by_name()

    reg_with_key = build_tool_registry(env={"BRAVE_API_KEY": "fake"})
    assert "web_search" in reg_with_key.tool_definitions_by_name()


@pytest.mark.asyncio
async def test_dispatch_arxiv_search():
    fake_hits = [
        type("PH", (), {
            "title": "Self-Refine", "source_url": "https://arxiv.org/abs/2303.17651",
            "excerpt": "...", "authority_score": 0.85,
            "authority_components": {"venue_tier": "neurips", "citations": 200,
                                     "recency_years": 2, "has_code": True},
        })()
    ]
    with patch("escalon.tools.arxiv_search", AsyncMock(return_value=fake_hits)):
        reg = build_tool_registry(env={})
        result = await dispatch_tool(
            registry=reg,
            name="arxiv_search",
            arguments={"query": "self-refine humor", "n": 5},
            context={"loop_id": "test", "iter_n": 1, "step": 1, "emit": lambda *a, **k: None},
        )
    assert "findings" in result
    assert len(result["findings"]) == 1
    assert result["findings"][0]["title"] == "Self-Refine"


@pytest.mark.asyncio
async def test_dispatch_unregistered_tool_returns_error():
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="web_search",
        arguments={"query": "x"},
        context={"loop_id": "t", "iter_n": 1, "step": 1, "emit": lambda *a, **k: None},
    )
    assert "error" in result
    assert "BRAVE_API_KEY" in result["error"]
```

- [ ] **Step 9.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_search.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'escalon.introspect.agent_tools'`

- [ ] **Step 9.3: Create `agent_tools.py` with search tools**

Create `src/escalon/introspect/agent_tools.py`:

```python
"""Agentic-selector tool layer: OpenAI tool definitions + dispatcher.

Tools split into:
  - search (key-gated, soft fallback per spec Q9)
  - reflection (always-on, see Task 10)
  - output (always-on, see Task 11)

Each dispatched tool emits events via context["emit"] so the frontend rail
renders live updates.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Callable

from ..tools import (
    arxiv_search as _arxiv_search,
    fetch_url as _fetch_url,
    github_code_search as _github_code_search,
    web_search as _web_search,
)


@dataclass
class RegisteredTool:
    """One tool available to the agentic selector."""
    name: str
    definition: dict           # OpenAI tools-spec entry
    handler: Callable[..., Any]  # async (arguments, context) -> dict


@dataclass
class ToolRegistry:
    """Collection of tools; gated by environment at construction time."""
    tools: list[RegisteredTool]

    def tool_definitions_by_name(self) -> dict[str, dict]:
        return {t.name: t.definition for t in self.tools}

    def tool_definitions_list(self) -> list[dict]:
        return [t.definition for t in self.tools]

    def get(self, name: str) -> RegisteredTool | None:
        for t in self.tools:
            if t.name == name:
                return t
        return None


# ─────────────────────────────────────────────────────────────────────────
# Search-tool definitions
# ─────────────────────────────────────────────────────────────────────────

def _search_def(name: str, description: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "search query, 4-8 words"},
                    "n": {"type": "integer", "description": "max results", "default": 3},
                },
                "required": ["query"],
            },
        },
    }


def _hit_to_finding(h: Any, query: str) -> dict:
    """Normalize various hit types (PaperHit, WebHit, CodeHit) into the discovery_finding payload shape."""
    return {
        "title": getattr(h, "title", "(untitled)"),
        "source_url": getattr(h, "source_url", getattr(h, "url", "")),
        "excerpt": getattr(h, "excerpt", "") or "",
        "authority_score": getattr(h, "authority_score", 0.0),
        "authority_components": getattr(h, "authority_components", {}) or {},
        "query": query,
    }


async def _handle_search(
    fn,
    arguments: dict,
    context: dict,
    *,
    tool_name: str,
) -> dict:
    """Generic search-tool handler — calls underlying search fn and emits events."""
    query = arguments.get("query", "")
    n = arguments.get("n", 3)
    emit = context.get("emit")
    if emit:
        emit("discovery_started", {"query": query, "trigger": "agentic", "tool": tool_name})

    try:
        hits = await fn(query, n=n)
    except Exception as e:
        if emit:
            emit("discovery_completed", {"query": query, "n_findings": 0,
                                         "error": f"{type(e).__name__}: {e}"})
        return {"error": f"{type(e).__name__}: {e}", "findings": []}

    findings = [_hit_to_finding(h, query) for h in hits]
    if emit:
        for f in findings:
            emit("discovery_finding", f)
        emit("discovery_completed", {"query": query, "n_findings": len(findings)})

    return {"findings": findings}


def _arxiv_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_arxiv_search, arguments, context, tool_name="arxiv_search")


def _web_search_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_web_search, arguments, context, tool_name="web_search")


def _github_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_github_code_search, arguments, context, tool_name="github_code_search")


async def _fetch_url_handler(arguments: dict, context: dict) -> dict:
    url = arguments.get("url", "")
    max_chars = arguments.get("max_chars", 20000)
    try:
        content = await _fetch_url(url, max_chars=max_chars)
        return {"content": content, "url": url}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}", "url": url}


def _fetch_url_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch a web page or paper URL and return up to max_chars of text. Use after arxiv_search/web_search to read content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 20000},
                },
                "required": ["url"],
            },
        },
    }


# ─────────────────────────────────────────────────────────────────────────
# Registry construction
# ─────────────────────────────────────────────────────────────────────────

def build_tool_registry(*, env: dict[str, str] | None = None) -> ToolRegistry:
    """Build a ToolRegistry honoring env-key gating per spec Q9.

    Args:
        env: dict to check for keys (default os.environ).
    """
    env = env if env is not None else dict(os.environ)
    tools: list[RegisteredTool] = []

    # arxiv — always available (anonymous works)
    tools.append(RegisteredTool(
        name="arxiv_search",
        definition=_search_def(
            "arxiv_search",
            "Search arXiv for academic papers matching a query. Returns up to n results with authority scores.",
        ),
        handler=_arxiv_handler,
    ))

    # fetch_url — always available
    tools.append(RegisteredTool(
        name="fetch_url",
        definition=_fetch_url_def(),
        handler=_fetch_url_handler,
    ))

    # web_search — gated by BRAVE_API_KEY
    if env.get("BRAVE_API_KEY"):
        tools.append(RegisteredTool(
            name="web_search",
            definition=_search_def(
                "web_search",
                "Search the web (Brave) for blog posts, tutorials, or non-academic resources.",
            ),
            handler=_web_search_handler,
        ))

    # github_code_search — gated by GITHUB_TOKEN (anon also works at low rate; keep gated for now)
    if env.get("GITHUB_TOKEN"):
        tools.append(RegisteredTool(
            name="github_code_search",
            definition=_search_def(
                "github_code_search",
                "Search GitHub code for working implementations of a technique.",
            ),
            handler=_github_handler,
        ))

    return ToolRegistry(tools=tools)


# ─────────────────────────────────────────────────────────────────────────
# Dispatcher
# ─────────────────────────────────────────────────────────────────────────

async def dispatch_tool(
    *,
    registry: ToolRegistry,
    name: str,
    arguments: dict,
    context: dict,
) -> dict:
    """Look up a tool by name and call its handler.

    Returns either a success dict or `{"error": "..."}` for the agent to recover from.
    Tools that aren't registered (key missing) return a clear `error` payload
    explaining which key is missing.
    """
    t = registry.get(name)
    if t is None:
        return {"error": _missing_tool_error(name)}
    res = t.handler(arguments, context)
    if asyncio.iscoroutine(res):
        res = await res
    return res


def _missing_tool_error(name: str) -> str:
    return {
        "web_search": "tool 'web_search' not available — set BRAVE_API_KEY to enable Brave web search",
        "github_code_search": "tool 'github_code_search' not available — set GITHUB_TOKEN to enable",
    }.get(name, f"tool {name!r} not registered")
```

- [ ] **Step 9.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_search.py -v`

Expected: all 4 PASS.

- [ ] **Step 9.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/introspect/agent_tools.py tests/introspect/test_agent_tools_search.py
git commit -m "feat(introspect): agent_tools registry with key-gated search tools"
```

---

### Task 10: Agent tools — reflection tools

**Files:**
- Modify: `src/escalon/introspect/agent_tools.py`
- Test: `tests/introspect/test_agent_tools_reflection.py` (NEW)

- [ ] **Step 10.1: Write failing test**

Create `tests/introspect/test_agent_tools_reflection.py`:

```python
"""Reflection-tool dispatch (Task 10)."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.introspect.agent_tools import build_tool_registry, dispatch_tool
from escalon.loop.proposal_library import ProposalLibrary
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


@pytest.mark.asyncio
async def test_read_proposal_library_empty(conn):
    reg = build_tool_registry(env={})
    assert "read_proposal_library" in reg.tool_definitions_by_name()
    result = await dispatch_tool(
        registry=reg,
        name="read_proposal_library",
        arguments={},
        context={"loop_id": "loop1", "conn": conn, "emit": lambda *a, **k: None,
                 "iter_n": 1, "step": 1},
    )
    assert result == {"proposals": []}


@pytest.mark.asyncio
async def test_read_proposal_library_with_records(conn):
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    lib.register(
        name="vtr", description="verify then refine",
        plan=[{"strategy": "self-refine", "target": "block_0", "hyperparams": {}}],
        source_urls=[], rationale="r",
    )
    lib.bump_pick("vtr")

    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="read_proposal_library", arguments={},
        context={"loop_id": "loop1", "conn": conn, "emit": lambda *a, **k: None,
                 "iter_n": 1, "step": 1},
    )
    assert len(result["proposals"]) == 1
    assert result["proposals"][0]["name"] == "vtr"
    assert result["proposals"][0]["pick_count"] == 1
```

- [ ] **Step 10.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_reflection.py -v`

Expected: FAIL — `read_proposal_library` not registered.

- [ ] **Step 10.3: Add reflection tools to agent_tools.py**

Open `src/escalon/introspect/agent_tools.py`. ADD these handlers and definitions BEFORE `build_tool_registry`:

```python
# ─────────────────────────────────────────────────────────────────────────
# Reflection tools
# ─────────────────────────────────────────────────────────────────────────

def _read_lineage_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_lineage",
            "description": "Read a prior variant's spec, score, per-criterion scores, and last 3 failure traces.",
            "parameters": {
                "type": "object",
                "properties": {
                    "version_id": {"type": "string"},
                },
                "required": ["version_id"],
            },
        },
    }


async def _read_lineage_handler(arguments: dict, context: dict) -> dict:
    """Read a lineage node from the conn passed in context."""
    import json as _json
    conn = context.get("conn")
    if conn is None:
        return {"error": "no conn in context"}
    version_id = arguments.get("version_id", "")
    row = conn.execute(
        "SELECT id, parent_id, score, version_json, failure_reason "
        "FROM lineage_nodes WHERE id = ?",
        (version_id,),
    ).fetchone()
    if row is None:
        return {"error": f"version {version_id!r} not found"}
    return {
        "version_id": row["id"],
        "parent_id": row["parent_id"],
        "score": row["score"],
        "spec": _json.loads(row["version_json"]) if row["version_json"] else None,
        "failure_reason": row["failure_reason"],
    }


def _read_council_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_council_breakdown",
            "description": "Read per-persona and per-model score breakdown for a variant. Use to diagnose council disagreement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "variant_id": {"type": "string"},
                },
                "required": ["variant_id"],
            },
        },
    }


async def _read_council_handler(arguments: dict, context: dict) -> dict:
    """Reads council scoring data persisted alongside the variant."""
    import json as _json
    conn = context.get("conn")
    if conn is None:
        return {"error": "no conn in context"}
    variant_id = arguments.get("variant_id", "")
    row = conn.execute(
        "SELECT council_scores_json FROM lineage_nodes WHERE id = ?",
        (variant_id,),
    ).fetchone()
    if row is None or not row["council_scores_json"]:
        return {"error": f"no council data for {variant_id!r}"}
    return {"council": _json.loads(row["council_scores_json"]), "variant_id": variant_id}


def _read_proposal_library_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_proposal_library",
            "description": "List composed strategies discovered in prior iters of this loop. Each has a name, plan, source URLs, pick_count, win_count.",
            "parameters": {"type": "object", "properties": {}},
        },
    }


async def _read_proposal_library_handler(arguments: dict, context: dict) -> dict:
    """Returns ProposalLibrary records for the loop in context."""
    from ..loop.proposal_library import ProposalLibrary
    conn = context.get("conn")
    loop_id = context.get("loop_id")
    if conn is None or loop_id is None:
        return {"error": "no conn/loop_id in context"}
    lib = ProposalLibrary(conn=conn, loop_id=loop_id)
    return {
        "proposals": [
            {
                "name": r.name,
                "description": r.description,
                "plan": r.plan,
                "source_urls": r.source_urls,
                "rationale": r.rationale,
                "pick_count": r.pick_count,
                "win_count": r.win_count,
            }
            for r in lib.list()
        ]
    }
```

Then in `build_tool_registry`, AFTER the existing tool appends but BEFORE the function returns, add:

```python
    # Reflection tools — always available
    tools.append(RegisteredTool(
        name="read_lineage", definition=_read_lineage_def(),
        handler=_read_lineage_handler,
    ))
    tools.append(RegisteredTool(
        name="read_council_breakdown", definition=_read_council_def(),
        handler=_read_council_handler,
    ))
    tools.append(RegisteredTool(
        name="read_proposal_library", definition=_read_proposal_library_def(),
        handler=_read_proposal_library_handler,
    ))
```

> Note: `lineage_nodes.council_scores_json` may not exist in the current schema. The test for `read_council_breakdown` is deferred to Task 12 once the schema is verified. The unit test in this task only covers `read_proposal_library`.

- [ ] **Step 10.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_reflection.py -v`

Expected: both tests PASS.

- [ ] **Step 10.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/introspect/agent_tools.py tests/introspect/test_agent_tools_reflection.py
git commit -m "feat(introspect): reflection tools (read_lineage, read_council_breakdown, read_proposal_library)"
```

---

### Task 11: Agent tools — output tools (`propose_composition`, `final_picks`) + validation

**Files:**
- Modify: `src/escalon/introspect/agent_tools.py`
- Test: `tests/introspect/test_agent_tools_output.py` (NEW)

- [ ] **Step 11.1: Write failing test**

Create `tests/introspect/test_agent_tools_output.py`:

```python
"""Output-tool validation + dispatch (Task 11)."""
from __future__ import annotations

import sqlite3

import pytest

from escalon.introspect.agent_tools import (
    build_tool_registry,
    dispatch_tool,
    validate_composed_plan,
)
from escalon.loop.proposal_library import ProposalLibrary
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def test_validate_plan_accepts_known_atomics():
    plan = [
        {"strategy": "self-consistency", "target": "block_0",
         "hyperparams": {"self_consistency_n": 5, "aggregator": "majority"}},
        {"strategy": "critic-insert", "target": "block_0",
         "hyperparams": {"critic_prompt": "rate it"}},
    ]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert ok, f"plan should validate: {err}"


def test_validate_plan_rejects_unknown_strategy():
    plan = [{"strategy": "decomposer", "target": "block_0", "hyperparams": {}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "decomposer" in err.lower()


def test_validate_plan_rejects_unknown_target():
    plan = [{"strategy": "self-refine", "target": "nope_block", "hyperparams": {}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "target" in err.lower()


def test_validate_plan_rejects_unknown_hyperparam():
    plan = [{"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"beam_search_width": 4}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok
    assert "beam_search_width" in err


def test_validate_plan_rejects_oversized_hyperparam():
    plan = [{"strategy": "self-refine", "target": "block_0",
             "hyperparams": {"max_iters": 999}}]
    ok, err = validate_composed_plan(plan, valid_block_ids={"block_0"})
    assert not ok


@pytest.mark.asyncio
async def test_propose_composition_registers_in_library(conn):
    reg = build_tool_registry(env={})
    emitted = []
    result = await dispatch_tool(
        registry=reg, name="propose_composition",
        arguments={
            "name": "vtr",
            "description": "verify then refine",
            "plan": [
                {"strategy": "critic-insert", "target": "block_0", "hyperparams": {}},
                {"strategy": "self-refine", "target": "block_0",
                 "hyperparams": {"max_iters": 2}},
            ],
            "source_urls": ["https://arxiv.org/abs/x"],
            "rationale": "smoke test",
        },
        context={
            "loop_id": "loop1", "conn": conn,
            "valid_block_ids": ["block_0"],
            "emit": lambda kind, data: emitted.append((kind, data)),
            "iter_n": 1, "step": 1,
        },
    )
    assert result.get("registered") is True
    # Library has it
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    assert len(lib.list()) == 1
    # Event was emitted
    assert any(k == "strategy_proposed" for k, _ in emitted)


@pytest.mark.asyncio
async def test_propose_composition_rejects_invalid_plan(conn):
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="propose_composition",
        arguments={
            "name": "bad",
            "description": "x",
            "plan": [{"strategy": "decomposer", "target": "block_0", "hyperparams": {}}],
            "source_urls": [], "rationale": "r",
        },
        context={
            "loop_id": "loop1", "conn": conn, "valid_block_ids": ["block_0"],
            "emit": lambda *a, **k: None, "iter_n": 1, "step": 1,
        },
    )
    assert "error" in result
    # Library is empty
    lib = ProposalLibrary(conn=conn, loop_id="loop1")
    assert lib.list() == []


@pytest.mark.asyncio
async def test_final_picks_validates_composed_inline(conn):
    reg = build_tool_registry(env={})
    result = await dispatch_tool(
        registry=reg, name="final_picks",
        arguments={
            "picks": [
                {"kind": "atomic", "strategy": "self-consistency",
                 "target": "block_0", "rationale": "r",
                 "hyperparams": {"self_consistency_n": 3}},
                {"kind": "composed", "name": "vtr",
                 "plan": [
                    {"strategy": "self-refine", "target": "block_0",
                     "hyperparams": {"max_iters": 2}},
                 ],
                 "rationale": "r"},
            ],
            "research_trace": {"queries_run": [], "papers_read": [],
                                "library_proposals_consulted": [],
                                "synthesis_reasoning": "x"},
        },
        context={
            "loop_id": "loop1", "conn": conn, "valid_block_ids": ["block_0"],
            "emit": lambda *a, **k: None, "iter_n": 1, "step": 5,
        },
    )
    assert result.get("terminating") is True
    assert len(result["picks"]) == 2
```

- [ ] **Step 11.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_output.py -v`

Expected: FAIL — `validate_composed_plan` not exported.

- [ ] **Step 11.3: Add output tools + validation**

Open `src/escalon/introspect/agent_tools.py`. ADD this constant near the top (after imports):

```python
ATOMIC_STRATEGIES = frozenset({
    "prompt-rewrite", "critic-insert", "self-consistency", "self-refine", "context-compress",
})

ALLOWED_HYPERPARAMS: dict[str, dict] = {
    # name -> {type: type-checker fn, max?: numeric_limit}
    "max_iters":            {"type": int,   "max": 8},
    "self_consistency_n":   {"type": int,   "max": 7},
    "aggregator":           {"type": str,   "values": {"majority", "exact_match", "llm_vote"}},
    "judge_model":          {"type": str,   "max_len": 200},
    "critic_prompt":        {"type": str,   "max_len": 2000},
    "new_prompt_directive": {"type": str,   "max_len": 2000},
}


def validate_composed_plan(
    plan: list[dict],
    *,
    valid_block_ids: set[str],
) -> tuple[bool, str]:
    """Return (ok, error_message). Validates atomic-only rule + hyperparam allowlist."""
    if not isinstance(plan, list) or not plan:
        return False, "plan must be a non-empty list"
    for i, move in enumerate(plan):
        if not isinstance(move, dict):
            return False, f"plan[{i}] must be a dict"
        strat = move.get("strategy")
        if strat not in ATOMIC_STRATEGIES:
            return False, f"plan[{i}].strategy {strat!r} not in atomic library {sorted(ATOMIC_STRATEGIES)}"
        target = move.get("target")
        if target not in valid_block_ids:
            return False, f"plan[{i}].target {target!r} not a valid block id; valid: {sorted(valid_block_ids)}"
        hp = move.get("hyperparams") or {}
        if not isinstance(hp, dict):
            return False, f"plan[{i}].hyperparams must be a dict"
        for k, v in hp.items():
            spec = ALLOWED_HYPERPARAMS.get(k)
            if spec is None:
                return False, f"plan[{i}].hyperparams.{k} is not in allowlist {sorted(ALLOWED_HYPERPARAMS.keys())}"
            t = spec["type"]
            if not isinstance(v, t):
                return False, f"plan[{i}].hyperparams.{k} must be {t.__name__}"
            if "max" in spec and isinstance(v, (int, float)) and v > spec["max"]:
                return False, f"plan[{i}].hyperparams.{k}={v} exceeds max {spec['max']}"
            if "max_len" in spec and isinstance(v, str) and len(v) > spec["max_len"]:
                return False, f"plan[{i}].hyperparams.{k} length {len(v)} exceeds max {spec['max_len']}"
            if "values" in spec and v not in spec["values"]:
                return False, f"plan[{i}].hyperparams.{k}={v!r} not in {sorted(spec['values'])}"
    return True, "ok"
```

THEN add the output tool definitions and handlers (place before `build_tool_registry`):

```python
def _propose_composition_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "propose_composition",
            "description": "Register a NEW named composed strategy in this loop's proposal library so future iterations can pick it. Plan must use only atomic strategies with allowed hyperparams. Idempotent on name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "short snake_case identifier"},
                    "description": {"type": "string"},
                    "plan": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "strategy": {"type": "string"},
                                "target": {"type": "string"},
                                "hyperparams": {"type": "object"},
                            },
                            "required": ["strategy", "target"],
                        },
                    },
                    "source_urls": {"type": "array", "items": {"type": "string"}},
                    "rationale": {"type": "string"},
                },
                "required": ["name", "description", "plan", "rationale"],
            },
        },
    }


async def _propose_composition_handler(arguments: dict, context: dict) -> dict:
    """Validate plan, register in proposal library, emit strategy_proposed event."""
    from ..loop.proposal_library import ProposalLibrary

    valid_blocks = set(context.get("valid_block_ids", []))
    plan = arguments.get("plan", [])
    ok, err = validate_composed_plan(plan, valid_block_ids=valid_blocks)
    if not ok:
        return {"error": f"plan invalid: {err}"}

    name = arguments.get("name", "")
    description = arguments.get("description", "")
    source_urls = arguments.get("source_urls", []) or []
    rationale = arguments.get("rationale", "")

    conn = context.get("conn")
    loop_id = context.get("loop_id")
    if conn is None or loop_id is None:
        return {"error": "no conn/loop_id in context"}

    lib = ProposalLibrary(conn=conn, loop_id=loop_id)
    lib.register(
        name=name, description=description, plan=plan,
        source_urls=source_urls, rationale=rationale,
    )

    emit = context.get("emit")
    if emit:
        emit("strategy_proposed", {
            "proposal_id": f"{loop_id}:{name}",
            "name": name,
            "description": description,
            "estimated_effort": "composed",
            "authority_score": 0.0,  # composed strategies don't have authority scores
            "source_urls": source_urls,
            "rationale": rationale,
            "status": "auto_injected",
        })
    return {"registered": True, "name": name}


def _final_picks_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "final_picks",
            "description": "Terminate the agentic loop. Emit the picks for the engine to execute, plus a research_trace for telemetry. Each pick has kind='atomic' or kind='composed' (with inline plan). Composed picks are validated.",
            "parameters": {
                "type": "object",
                "properties": {
                    "picks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {"type": "string", "enum": ["atomic", "composed"]},
                                "strategy": {"type": "string"},
                                "target": {"type": "string"},
                                "rationale": {"type": "string"},
                                "hyperparams": {"type": "object"},
                                "name": {"type": "string"},
                                "plan": {"type": "array"},
                                "source_urls": {"type": "array", "items": {"type": "string"}},
                                "expected_gain": {"type": "number"},
                            },
                            "required": ["kind"],
                        },
                    },
                    "research_trace": {
                        "type": "object",
                        "properties": {
                            "queries_run": {"type": "array", "items": {"type": "string"}},
                            "papers_read": {"type": "array"},
                            "library_proposals_consulted": {"type": "array", "items": {"type": "string"}},
                            "synthesis_reasoning": {"type": "string"},
                        },
                    },
                },
                "required": ["picks", "research_trace"],
            },
        },
    }


async def _final_picks_handler(arguments: dict, context: dict) -> dict:
    """Validate composed picks inline; mark loop as terminating."""
    valid_blocks = set(context.get("valid_block_ids", []))
    picks = arguments.get("picks", [])
    if not isinstance(picks, list) or not picks:
        return {"error": "picks must be a non-empty list"}

    for i, p in enumerate(picks):
        kind = p.get("kind")
        if kind == "atomic":
            strat = p.get("strategy")
            if strat not in ATOMIC_STRATEGIES:
                return {"error": f"picks[{i}].strategy {strat!r} not atomic"}
            if p.get("target") not in valid_blocks:
                return {"error": f"picks[{i}].target invalid"}
        elif kind == "composed":
            ok, err = validate_composed_plan(p.get("plan", []), valid_block_ids=valid_blocks)
            if not ok:
                return {"error": f"picks[{i}] composed plan invalid: {err}"}
        else:
            return {"error": f"picks[{i}].kind {kind!r} must be 'atomic' or 'composed'"}

    return {
        "terminating": True,
        "picks": picks,
        "research_trace": arguments.get("research_trace", {}),
    }
```

THEN in `build_tool_registry`, ADD before return:

```python
    # Output tools — always available
    tools.append(RegisteredTool(
        name="propose_composition", definition=_propose_composition_def(),
        handler=_propose_composition_handler,
    ))
    tools.append(RegisteredTool(
        name="final_picks", definition=_final_picks_def(),
        handler=_final_picks_handler,
    ))
```

- [ ] **Step 11.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agent_tools_output.py -v`

Expected: all 7 PASS.

- [ ] **Step 11.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/introspect/agent_tools.py tests/introspect/test_agent_tools_output.py
git commit -m "feat(introspect): output tools (propose_composition, final_picks) + validation"
```

---

### Task 12: Agentic selector loop driver — happy path

**Files:**
- Create: `src/escalon/introspect/agentic_selector.py`
- Test: `tests/introspect/test_agentic_selector.py` (NEW)

- [ ] **Step 12.1: Write failing test**

Create `tests/introspect/test_agentic_selector.py`:

```python
"""Agentic selector loop driver — happy path (Task 12)."""
from __future__ import annotations

import sqlite3
from unittest.mock import AsyncMock, patch

import pytest

from escalon.eval.client import LLMClient, ToolCall, ToolCallResult
from escalon.introspect.agentic_selector import agentic_select_strategies
from escalon.loop.storage import init_schema


@pytest.fixture
def conn(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


@pytest.mark.asyncio
async def test_agentic_selector_terminates_on_final_picks(conn, monkeypatch):
    """Mocked LLM emits final_picks immediately — selector returns picks unchanged."""

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        return ToolCallResult(
            content=None,
            tool_calls=[
                ToolCall(
                    id="c1", name="final_picks",
                    arguments={
                        "picks": [
                            {"kind": "atomic", "strategy": "self-consistency",
                             "target": "block_0", "rationale": "test"},
                        ],
                        "research_trace": {"queries_run": [], "papers_read": [],
                                            "library_proposals_consulted": [],
                                            "synthesis_reasoning": ""},
                    },
                ),
            ],
            tokens_in=10, tokens_out=20, reasoning_tokens=5,
        )

    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat):
        result = await agentic_select_strategies(
            loop_id="loop1",
            iter_n=1,
            conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="root cause: weak prompt",
            emit=lambda kind, data: emitted.append((kind, data)),
            env={},
        )

    assert result.picks_kind_breakdown == {"atomic": 1, "composed": 0}
    assert len(result.picks) == 1
    assert result.picks[0]["strategy"] == "self-consistency"
    assert result.steps_used == 1


@pytest.mark.asyncio
async def test_agentic_selector_runs_search_then_final(conn):
    """LLM does an arxiv search, then emits final_picks. Steps = 2."""

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        # First call → arxiv_search; second → final_picks
        # Decide based on number of messages so far
        n_assistant = sum(1 for m in messages if m.get("role") == "assistant")
        if n_assistant == 0:
            return ToolCallResult(
                content=None,
                tool_calls=[ToolCall(
                    id="c1", name="arxiv_search",
                    arguments={"query": "self-refine humor", "n": 3},
                )],
                tokens_in=10, tokens_out=20, reasoning_tokens=0,
            )
        return ToolCallResult(
            content=None,
            tool_calls=[ToolCall(
                id="c2", name="final_picks",
                arguments={
                    "picks": [{"kind": "atomic", "strategy": "self-refine",
                               "target": "block_0", "rationale": "from paper"}],
                    "research_trace": {"queries_run": ["self-refine humor"],
                                        "papers_read": [],
                                        "library_proposals_consulted": [],
                                        "synthesis_reasoning": ""},
                },
            )],
            tokens_in=10, tokens_out=20, reasoning_tokens=0,
        )

    fake_arxiv_hit = type("PH", (), {
        "title": "Self-Refine", "source_url": "https://arxiv.org/abs/2303.17651",
        "excerpt": "...", "authority_score": 0.8, "authority_components": {},
    })()
    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat), \
         patch("escalon.tools.arxiv_search", AsyncMock(return_value=[fake_arxiv_hit])):
        result = await agentic_select_strategies(
            loop_id="loop1",
            iter_n=1,
            conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="root: weak prompt",
            emit=lambda kind, data: emitted.append((kind, data)),
            env={},
        )

    assert result.steps_used == 2
    assert result.picks[0]["strategy"] == "self-refine"
    # Discovery events emitted
    assert any(k == "discovery_started" for k, _ in emitted)
    assert any(k == "discovery_finding" for k, _ in emitted)
```

- [ ] **Step 12.2: Run test to verify it fails**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agentic_selector.py -v`

Expected: FAIL — `ImportError: cannot import name 'agentic_select_strategies'`

- [ ] **Step 12.3: Implement the agentic selector**

Create `src/escalon/introspect/agentic_selector.py`:

```python
"""Agentic-selector loop driver.

Replaces the fixed `select_strategies` for the real_pipeline path. Runs an
OpenAI tool-calling loop with a step budget; GPT-5.5 chooses tools (search,
reflection, output) and terminates by calling `final_picks`.

Spec §Q1-Q9. Architecture: see docs/superpowers/specs/2026-04-26-agentic-research-selector-design.md
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable

from ..eval.client import LLMClient, ToolCall
from .agent_tools import (
    ToolRegistry,
    build_tool_registry,
    dispatch_tool,
)

log = logging.getLogger(__name__)

DEFAULT_STEP_BUDGET = int(os.environ.get("ESCALON_AGENTIC_STEP_BUDGET", "10"))
DEFAULT_MODEL = "openrouter/openai/gpt-5.5"

SYSTEM_PROMPT = """You are an autonomous research-driven optimizer for AI agents.
Each iteration, you have a budget of tool calls to:
  • search papers/web/code for techniques that mitigate the diagnosed failure mode
  • read prior variants' lineage and council disagreement
  • reuse compositions from the proposal library (built up across iters)
  • register NEW compositions (chains of atomic strategies) for future iters
  • emit final_picks(...) to terminate

Atomic strategies available: prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress.
Compositions are chains of these atomics with allowed hyperparams. Validation is strict.

Be efficient with tool calls. Surface your reasoning between calls.
"""


@dataclass
class AgenticSelectorResult:
    """What the agentic selector returns to the engine."""
    picks: list[dict]                              # the final picks (atomic + composed mix)
    research_trace: dict                           # provenance from final_picks
    steps_used: int                                # tool calls consumed (excluding final_picks)
    tools_called: dict[str, int]                   # tool_name -> count
    picks_kind_breakdown: dict[str, int]           # {"atomic": N, "composed": M}
    coerced: bool = False                          # True if hit step budget and forced final_picks


async def agentic_select_strategies(
    *,
    loop_id: str,
    iter_n: int,
    conn: sqlite3.Connection,
    valid_block_ids: set[str],
    diagnosis_summary: str,
    emit: Callable[[str, dict], None],
    env: dict[str, str] | None = None,
    model: str = DEFAULT_MODEL,
    step_budget: int = DEFAULT_STEP_BUDGET,
    client: LLMClient | None = None,
) -> AgenticSelectorResult:
    """Drive the GPT-5.5 tool-calling loop for ONE iter. Returns picks + telemetry."""
    if client is None:
        client = LLMClient()
    registry = build_tool_registry(env=env or dict(os.environ))

    context = {
        "loop_id": loop_id, "iter_n": iter_n, "conn": conn,
        "valid_block_ids": list(valid_block_ids),
        "emit": emit,
        "step": 0,
    }
    tools_called: dict[str, int] = {}

    user_prompt = (
        f"Loop {loop_id}, iter {iter_n}.\n\n"
        f"Diagnosis summary:\n{diagnosis_summary}\n\n"
        f"Valid block ids you can target: {sorted(valid_block_ids)}\n\n"
        f"Available tools: {sorted(t.name for t in registry.tools)}\n"
        f"Step budget: {step_budget} tool calls. Emit final_picks(...) when ready."
    )
    messages: list[dict] = [{"role": "user", "content": user_prompt}]

    steps_used = 0
    final_args: dict | None = None
    coerced = False

    for step in range(1, step_budget + 1):
        context["step"] = step
        resp = await client.complete_with_tools(
            model,
            messages=messages,
            tools=registry.tool_definitions_list(),
            tool_choice="auto",
            system=SYSTEM_PROMPT,
            max_tokens=4000,
            temperature=0.2,
        )

        # Surface narrative content if present
        if resp.content:
            emit("selector_thought", {
                "iter_n": iter_n, "step": step, "content": resp.content,
            })

        if not resp.tool_calls:
            # No tool call and no usable content — break and coerce
            break

        # Append assistant message (with tool_calls) for context
        messages.append({
            "role": "assistant",
            "content": resp.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name,
                              "arguments": json.dumps(tc.arguments)}}
                for tc in resp.tool_calls
            ],
        })

        # Process each tool call (usually 1)
        for tc in resp.tool_calls:
            steps_used += 1
            tools_called[tc.name] = tools_called.get(tc.name, 0) + 1
            tool_result = await dispatch_tool(
                registry=registry, name=tc.name, arguments=tc.arguments, context=context,
            )
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(tool_result),
            })

            if tc.name == "final_picks" and tool_result.get("terminating"):
                final_args = tool_result
                break

        if final_args is not None:
            break

    # Coercion path: hit step budget without final_picks (Q8-B)
    if final_args is None:
        coerced = True
        emit("step_budget_exceeded", {"iter_n": iter_n, "steps_used": steps_used})

        coerce_msg = (
            "Step budget exhausted. Emit final_picks now with whatever you have. "
            "Partial research is OK. Use only the final_picks tool."
        )
        messages.append({"role": "user", "content": coerce_msg})
        final_only = ToolRegistry(tools=[t for t in registry.tools if t.name == "final_picks"])

        resp = await client.complete_with_tools(
            model, messages=messages,
            tools=final_only.tool_definitions_list(),
            tool_choice={"type": "function", "function": {"name": "final_picks"}},
            system=SYSTEM_PROMPT, max_tokens=4000, temperature=0.0,
        )
        if resp.tool_calls:
            for tc in resp.tool_calls:
                if tc.name == "final_picks":
                    tool_result = await dispatch_tool(
                        registry=registry, name="final_picks",
                        arguments=tc.arguments, context=context,
                    )
                    if tool_result.get("terminating"):
                        final_args = tool_result
                        break

    if final_args is None:
        # Total fall-through. Caller should fall back to archetype defaults.
        return AgenticSelectorResult(
            picks=[], research_trace={},
            steps_used=steps_used,
            tools_called=tools_called,
            picks_kind_breakdown={"atomic": 0, "composed": 0},
            coerced=coerced,
        )

    picks = final_args.get("picks", [])
    breakdown = {"atomic": 0, "composed": 0}
    for p in picks:
        breakdown[p.get("kind", "atomic")] = breakdown.get(p.get("kind", "atomic"), 0) + 1

    return AgenticSelectorResult(
        picks=picks,
        research_trace=final_args.get("research_trace", {}),
        steps_used=steps_used,
        tools_called=tools_called,
        picks_kind_breakdown=breakdown,
        coerced=coerced,
    )
```

- [ ] **Step 12.4: Run test to verify it passes**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agentic_selector.py -v`

Expected: both tests PASS.

- [ ] **Step 12.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/introspect/agentic_selector.py tests/introspect/test_agentic_selector.py
git commit -m "feat(introspect): agentic_select_strategies tool-calling loop driver"
```

---

### Task 13: Agentic selector — coercion path test (Q8-B)

**Files:**
- Modify: `tests/introspect/test_agentic_selector.py` (APPEND)

- [ ] **Step 13.1: Append coercion test**

Add to the END of `tests/introspect/test_agentic_selector.py`:

```python
@pytest.mark.asyncio
async def test_agentic_selector_coerces_at_step_budget(conn):
    """LLM never emits final_picks; selector hits budget, coerces final pick."""
    call_count = {"n": 0}

    async def fake_chat(model, messages, *, tools, tool_choice, max_tokens, temperature, system):
        call_count["n"] += 1
        # During budget loop: keep calling arxiv_search forever
        # On coercion call (last one), emit final_picks
        if call_count["n"] <= 3:
            return ToolCallResult(
                content=None,
                tool_calls=[ToolCall(
                    id=f"c{call_count['n']}", name="arxiv_search",
                    arguments={"query": "stuck", "n": 3},
                )],
                tokens_in=10, tokens_out=20, reasoning_tokens=0,
            )
        # Coercion call — model finally emits final_picks
        return ToolCallResult(
            content=None,
            tool_calls=[ToolCall(
                id="cfinal", name="final_picks",
                arguments={
                    "picks": [{"kind": "atomic", "strategy": "self-consistency",
                               "target": "block_0", "rationale": "coerced"}],
                    "research_trace": {"queries_run": ["stuck"], "papers_read": [],
                                        "library_proposals_consulted": [],
                                        "synthesis_reasoning": "ran out of steps"},
                },
            )],
            tokens_in=10, tokens_out=20, reasoning_tokens=0,
        )

    fake_hit = type("PH", (), {
        "title": "X", "source_url": "https://x", "excerpt": "",
        "authority_score": 0.5, "authority_components": {},
    })()
    emitted = []
    with patch.object(LLMClient, "complete_with_tools", side_effect=fake_chat), \
         patch("escalon.tools.arxiv_search", AsyncMock(return_value=[fake_hit])):
        result = await agentic_select_strategies(
            loop_id="loop1", iter_n=1, conn=conn,
            valid_block_ids={"block_0"},
            diagnosis_summary="x",
            emit=lambda k, d: emitted.append((k, d)),
            env={},
            step_budget=3,  # tight budget to force coercion
        )

    assert result.coerced is True
    assert any(k == "step_budget_exceeded" for k, _ in emitted)
    assert len(result.picks) == 1
    assert result.picks[0]["rationale"] == "coerced"
```

- [ ] **Step 13.2: Run test**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/introspect/test_agentic_selector.py -v`

Expected: 3 PASS (the new coercion test plus the two from Task 12).

- [ ] **Step 13.3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add tests/introspect/test_agentic_selector.py
git commit -m "test(agentic-selector): coercion path on step budget exhaustion"
```

---

### Task 14: Wire `agentic_select_strategies` into `real_pipeline.py`

**Files:**
- Modify: `src/escalon/loop/real_pipeline.py`
- Test: smoke via existing tests

- [ ] **Step 14.1: Read the current `real_meta_select_fn`**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && sed -n '195,260p' src/escalon/loop/real_pipeline.py`

Expected: shows the function from Task 12-bug-fix earlier (`max_picks=3`, returning a list of picks). Note the surrounding context to preserve imports + signature.

- [ ] **Step 14.2: Replace the function body**

In `src/escalon/loop/real_pipeline.py`, find `async def real_meta_select_fn(**kwargs: Any) -> StrategyPick | None:`. Note that the agentic selector returns a different shape (list of pick dicts, possibly mixing atomic and composed). The engine accepts `list[StrategyPick]` already, but composed picks need to use the existing `ComposedPick` type from `api/models.py`.

Replace the entire `real_meta_select_fn` body with:

```python
    async def real_meta_select_fn(**kwargs: Any) -> Any:
        """Agentic selector — GPT-5.5 with tool calling per iter (Spec §Q1-Q9)."""
        import logging
        try:
            from ..introspect.agentic_selector import agentic_select_strategies
            from ..api.models import StrategyPick, ComposedPick, AtomicMove

            arch = kwargs.get("arch")
            num_blocks = getattr(arch, "num_blocks", 1) if arch else 1
            valid_block_ids = {f"block_{i}" for i in range(num_blocks)}
            valid_block_ids.add("whole_agent")
            valid_block_ids.add("solo_block")
            # Add real block ids if cached spec is available
            cached_spec = next(iter(_spec_cache.values()), None)
            if cached_spec is not None:
                for b in cached_spec.blocks:
                    if hasattr(b, "id"):
                        valid_block_ids.add(b.id)

            diagnosis = kwargs.get("diagnosis")
            diag_summary = "no diagnosis available"
            if diagnosis is not None:
                parts = [f"root_cause: {getattr(diagnosis, 'root_cause', '?')}"]
                if getattr(diagnosis, "council_disagreement", None):
                    parts.append(f"council: {diagnosis.council_disagreement.summary}")
                if getattr(diagnosis, "block_blame", None):
                    blamed = [b.block_id for b in diagnosis.block_blame[:3]]
                    parts.append(f"top_blame: {blamed}")
                diag_summary = "\n".join(parts)

            loop_id = kwargs.get("loop_id") or _current_loop_id()
            iter_n = kwargs.get("iter_n", 0)
            conn = kwargs.get("conn") or _open_conn()
            emit = kwargs.get("emit") or (lambda k, d: None)

            result = await agentic_select_strategies(
                loop_id=loop_id,
                iter_n=iter_n,
                conn=conn,
                valid_block_ids=valid_block_ids,
                diagnosis_summary=diag_summary,
                emit=emit,
                client=client,
            )

            # Persist telemetry
            try:
                conn.execute(
                    "UPDATE iterations SET selector_steps_used = ?, "
                    "selector_tools_called_json = ?, iter_research_trace_json = ? "
                    "WHERE loop_id = ? AND iter_n = ?",
                    (result.steps_used, json.dumps(result.tools_called),
                     json.dumps(result.research_trace), loop_id, iter_n),
                )
            except sqlite3.OperationalError as e:
                # Tolerate iter table name mismatch — telemetry is best-effort
                logging.debug("telemetry persist skipped: %s", e)

            # Convert result.picks (list of dicts) → engine-friendly types
            engine_picks = []
            for p in result.picks:
                kind = p.get("kind", "atomic")
                if kind == "atomic":
                    engine_picks.append(StrategyPick(
                        strategy=p["strategy"],
                        target=p["target"],
                        rationale=p.get("rationale", ""),
                        expected_gain=float(p.get("expected_gain", 0.0)),
                        expected_cost=0,
                    ))
                elif kind == "composed":
                    plan = p.get("plan", [])
                    moves = [
                        AtomicMove(
                            strategy=m["strategy"],
                            target=m["target"],
                            hyperparams=m.get("hyperparams", {}),
                        )
                        for m in plan
                    ]
                    engine_picks.append(ComposedPick(
                        name=p.get("name", "composed"),
                        plan=moves,
                        rationale=p.get("rationale", ""),
                        source_urls=p.get("source_urls", []),
                    ))

            if not engine_picks:
                # Fall through — engine handles None by incrementing plateau counter
                logging.warning("agentic selector returned no picks (loop=%s iter=%d)",
                                loop_id, iter_n)
                return None

            return engine_picks  # engine accepts list
        except Exception as e:
            logging.warning("agentic meta-select failed: %s", e)
            return None
```

> Note: This step assumes the existence of `_spec_cache`, `_current_loop_id`, `_open_conn` helpers in `real_pipeline.py`. If they don't exist by those names, find the equivalent helpers (e.g., `_loop_id_from_engine_state()`) and substitute. If the engine doesn't currently pass `loop_id`, `iter_n`, `conn`, or `emit` to `meta_select_fn`, the integration step needs an engine.py change — check `src/escalon/loop/engine.py` line ~520 (`result = await meta_select_fn(...)`) to see what kwargs it currently passes. If those four are missing, add them in a separate small edit and document it in the commit message. Also add `import json` and `import sqlite3` at the top of `real_pipeline.py` if not already imported.

Also add `ComposedPick` and `AtomicMove` to `api/models.py` if they don't exist:

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -n 'class ComposedPick\|class AtomicMove' src/escalon/api/models.py`

If either is missing, add to `src/escalon/api/models.py` near `class StrategyPick`:

```python
class AtomicMove(BaseModel):
    """One step in a composed strategy plan."""
    strategy: str
    target: str
    hyperparams: dict[str, Any] = Field(default_factory=dict)


class ComposedPick(BaseModel):
    """A composed strategy: chain of atomic moves with hyperparameters."""
    name: str
    plan: list[AtomicMove]
    rationale: str = ""
    source_urls: list[str] = Field(default_factory=list)
    expected_gain: float = 0.0
```

- [ ] **Step 14.3: Run existing pipeline tests**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/loop/test_real_pipeline.py tests/loop/test_api_loops.py -q`

Expected: PASS. Failures here mean the helper names (`_spec_cache`, `_open_conn`, etc.) need adjusting. Fix them inline based on actual symbols available in `real_pipeline.py`.

- [ ] **Step 14.4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add src/escalon/loop/real_pipeline.py src/escalon/api/models.py
git commit -m "feat(real_pipeline): wire agentic_select_strategies into meta_select_fn"
```

---

### Task 15: Frontend — `SelectorThoughtCard` component

**Files:**
- Create: `escalon-web/src/components/viewer/research/SelectorThoughtCard.tsx`
- Test: typecheck via tsc

- [ ] **Step 15.1: Create the component**

Create `escalon-web/src/components/viewer/research/SelectorThoughtCard.tsx`:

```tsx
import type { SelectorThoughtPayload } from "@/lib/types";

interface Props {
  payload: SelectorThoughtPayload;
}

export function SelectorThoughtCard({ payload }: Props) {
  return (
    <div className="lvr-thought">
      <div className="lvr-thought-head">
        <span className="lvr-iter">{payload.iter_n}</span>
        <span className="lvr-step">step {payload.step}</span>
      </div>
      <div className="lvr-thought-body">{payload.content}</div>
    </div>
  );
}
```

- [ ] **Step 15.2: Verify typecheck**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx --yes tsc --noEmit`

Expected: exit 0.

- [ ] **Step 15.3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add escalon-web/src/components/viewer/research/SelectorThoughtCard.tsx
git commit -m "feat(viewer): SelectorThoughtCard component for selector_thought events"
```

---

### Task 16: Frontend — wire `SelectorThoughtCard` into `ResearchNotesRail`

**Files:**
- Modify: `escalon-web/src/components/viewer/ResearchNotesRail.tsx`

- [ ] **Step 16.1: Read the existing rail**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -n 'reflection_emitted\|discovery_started\|strategy_proposed\|return\b' escalon-web/src/components/viewer/ResearchNotesRail.tsx | head -20`

Expected: shows where `reflections`, `discoveryGroups`, `proposals` are accumulated and rendered.

- [ ] **Step 16.2: Add `selector_thought` accumulation + render**

Open `escalon-web/src/components/viewer/ResearchNotesRail.tsx`. At the top of the component body where other arrays are declared, ADD:

```tsx
  const thoughts: { ts: string; payload: import("../../lib/types").SelectorThoughtPayload }[] = [];
```

In the `for (const e of events)` loop, ADD a branch:

```tsx
    } else if (e.kind === "selector_thought") {
      thoughts.push({ ts: e.ts, payload: e.data as unknown as import("../../lib/types").SelectorThoughtPayload });
```

After the existing `reflections.reverse()` etc., ADD:

```tsx
  thoughts.reverse();
```

Add the import at the top of the file (alongside other research-card imports):

```tsx
import { SelectorThoughtCard } from "./research/SelectorThoughtCard";
```

Then in the JSX return, find the section heading for reflections (e.g., `<div>REFLECTIONS</div>`). ADD a new section ABOVE the reflections section:

```tsx
      {thoughts.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>
            SELECTOR THOUGHTS
          </div>
          {thoughts.map((t, i) => (
            <SelectorThoughtCard key={i} payload={t.payload} />
          ))}
        </div>
      )}
```

Also update the count in the `<h3>` header (search for `{reflections.length + groupsRev.length + proposals.length}`):

Change to: `{reflections.length + groupsRev.length + proposals.length + thoughts.length}`

- [ ] **Step 16.3: Verify typecheck**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx --yes tsc --noEmit`

Expected: exit 0.

- [ ] **Step 16.4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add escalon-web/src/components/viewer/ResearchNotesRail.tsx
git commit -m "feat(viewer): render selector_thought events in ResearchNotesRail"
```

---

### Task 17: Frontend — `EventTicker` glyph for new event kinds

**Files:**
- Modify: `escalon-web/src/components/viewer/EventTicker.tsx`

- [ ] **Step 17.1: Read the existing glyph map**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && grep -A 20 'KIND_GLYPH' escalon-web/src/components/viewer/EventTicker.tsx | head -25`

Expected: shows the existing dictionary mapping event kinds to glyph + tone.

- [ ] **Step 17.2: Add new entries**

In `escalon-web/src/components/viewer/EventTicker.tsx`, find the `KIND_GLYPH` constant. ADD two entries (preserve existing entries):

```tsx
  selector_thought:    { glyph: "✎", tone: "muted" },
  step_budget_exceeded:{ glyph: "⚠", tone: "amber" },
```

If the existing `tone` union doesn't include `"amber"` (check the type signature), use `"accent"` for `step_budget_exceeded` instead.

- [ ] **Step 17.3: Verify typecheck**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx --yes tsc --noEmit`

Expected: exit 0.

- [ ] **Step 17.4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add escalon-web/src/components/viewer/EventTicker.tsx
git commit -m "feat(viewer): EventTicker glyphs for selector_thought + step_budget_exceeded"
```

---

### Task 18: Frontend — swap production `RunViewer` to redesigned components

**Files:**
- Modify: `escalon-web/src/routes/RunViewer.tsx`

- [ ] **Step 18.1: Read the current viewer + sim equivalent**

Run: `cd /Users/jollenshoulddai/Desktop/gamma && cat escalon-web/src/routes/RunViewer.tsx`
Then: `cat escalon-web/src/routes/RunViewerSim.tsx`

Take note of what the sim version does — the production swap should structurally match it but use real data sources (`useRun(bakeoffId)`, real loop_id, real events query).

- [ ] **Step 18.2: Rewrite RunViewer.tsx**

Replace the entire contents of `escalon-web/src/routes/RunViewer.tsx` with:

```tsx
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Matrix } from "@/components/viewer/Matrix";
import { MetricsBoard } from "@/components/viewer/MetricsBoard";
import { PipelineProgress } from "@/components/viewer/PipelineProgress";
import { LineageTreeLive } from "@/components/viewer/LineageTreeLive";
import { EventTicker } from "@/components/viewer/EventTicker";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { RubricRail } from "@/components/viewer/RubricRail";
import { ExportPanel } from "@/components/ExportPanel";
import { useRun } from "@/lib/run-entity";
import { api } from "@/lib/api";
import type { LoopEvent } from "@/lib/types";

export default function RunViewer() {
  const params = useParams();
  const bakeoffId = params.id ?? "";
  const run = useRun(bakeoffId);

  const events = useQuery({
    queryKey: ["loop-events", run.loop_id],
    queryFn: () =>
      run.loop_id ? api.listEvents(run.loop_id) : Promise.resolve({ events: [] as LoopEvent[] }),
    enabled: !!run.loop_id,
    refetchInterval: run.phase === "loop_running" ? 5_000 : false,
  });

  const tree = useQuery({
    queryKey: ["loop-tree", run.loop_id],
    queryFn: () =>
      run.loop_id ? api.getTree(run.loop_id) : Promise.resolve({ nodes: [] }),
    enabled: !!run.loop_id,
    refetchInterval: run.phase === "loop_running" ? 5_000 : false,
  });

  if (run.isLoading) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", bakeoffId]} />
        <div className="real-page"><p className="muted">loading…</p></div>
      </main>
    );
  }

  if (run.error || !run.bakeoff) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", bakeoffId]} />
        <div className="real-page"><p className="error">run not found</p></div>
      </main>
    );
  }

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", run.bakeoff.id]} />
      <div className="run-shell">
        <header className="run-top-bar">
          <span className="status-pill">{run.phase}</span>
          <span className="run-id">{run.bakeoff_id}</span>
          {run.loop_id && <span className="muted">loop: {run.loop_id}</span>}
        </header>
        <div className="run-body">
          <RunMain run={run} events={events.data?.events ?? []} treeNodes={tree.data?.nodes ?? []} />
          <RunRail run={run} events={events.data?.events ?? []} />
        </div>
      </div>
    </main>
  );
}

function RunMain({
  run,
  events,
  treeNodes,
}: {
  run: ReturnType<typeof useRun>;
  events: LoopEvent[];
  treeNodes: any[];
}) {
  const [selected, setSelected] = useState<string | null>(null);

  if (run.phase === "bakeoff_running") return <Matrix bakeoffId={run.bakeoff_id} />;
  if (run.phase === "bakeoff_done") return <BakeoffDoneCanvas run={run} />;

  if (run.phase === "loop_running" || run.phase === "loop_done") {
    return (
      <div className="loop-running-canvas">
        {run.loop_id && (
          <MetricsBoard
            loopId={run.loop_id}
            baselineScore={0.0}
            costCap={20}
            sparkline={[]}
          />
        )}
        <PipelineProgress events={events} />
        {run.loop_id && (
          <LineageTreeLive
            nodes={treeNodes}
            initialSelected={selected ?? undefined}
          />
        )}
        {run.phase === "loop_done" && run.loop_id && (
          <ExportPanel loopId={run.loop_id} />
        )}
      </div>
    );
  }
  return null;
}

function RunRail({ run, events }: { run: ReturnType<typeof useRun>; events: LoopEvent[] }) {
  return (
    <aside className="run-rail">
      <EventTicker events={events} />
      {run.loop_id && <ResearchNotesRail events={events} />}
      {run.loop_id && <RubricRail loopId={run.loop_id} events={events} />}
    </aside>
  );
}

function BakeoffDoneCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  const startLoop = useMutation({
    mutationFn: (executorModel: string) =>
      api.createLoop({
        name: `loop-from-${run.bakeoff_id}`,
        agent_archetype: "solo",
        task_description: "(carried from bake-off)",
        source: { kind: "describe", description: "(carried from bake-off)" },
        eval_source: { kind: "manual", rows: [] },
        strategies: [],
        budget: { usd_cap: 20, max_iters: 30, parallel: 3 },
        models: { executor: executorModel, judge: "openrouter/moonshotai/kimi-k2-0905", mutator: executorModel },
        bakeoff_id: run.bakeoff_id,
      } as any),
  });

  const winner = run.bakeoff?.models[0] ?? null;
  return (
    <div className="bakeoff-done">
      <Matrix bakeoffId={run.bakeoff_id} />
      {winner && (
        <div className="winner-cta">
          <p className="muted">auto-picked winner: <strong>{winner}</strong></p>
          <button type="button" className="btn-primary"
                  onClick={() => startLoop.mutate(winner)}
                  disabled={startLoop.isPending}>
            {startLoop.isPending ? "starting optimization…" : `start optimization with ${winner}`}
          </button>
          {startLoop.error && <p className="error">{String(startLoop.error)}</p>}
        </div>
      )}
    </div>
  );
}
```

> Note: `MetricsBoard` and `LineageTreeLive` may have prop signatures that differ from what's used here. Run `tsc --noEmit` (next step) to surface mismatches and fix them inline using the actual component signatures.

- [ ] **Step 18.3: Verify typecheck**

Run: `cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx --yes tsc --noEmit 2>&1 | head -30`

Expected: exit 0. If there are errors, fix the prop mismatches inline (most likely `MetricsBoard` requires `baselineScore` from real run data — adjust to use `run.baseline_score ?? 0` if available, or remove the prop).

If `api.getTree` doesn't exist, add it to `escalon-web/src/lib/api.ts`:

```ts
  getTree(loopId: string) {
    return http<{ nodes: any[] }>("GET", `/api/loops/${loopId}/tree`);
  },
```

- [ ] **Step 18.4: Manual smoke test**

Open browser to `http://localhost:5173/runs/<any-existing-loop-id>` (you have several from prior smoke tests). Verify:
- Page renders without errors
- `MetricsBoard` shows score data
- `PipelineProgress` shows step progress
- `LineageTreeLive` renders nodes
- `EventTicker` and `ResearchNotesRail` are in the right rail

If servers aren't running:

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run dev
# (separate terminal)
cd /Users/jollenshoulddai/Desktop/gamma && PYTHONPATH=src .venv/bin/uvicorn escalon.api.main:app --port 8000
```

- [ ] **Step 18.5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add escalon-web/src/routes/RunViewer.tsx escalon-web/src/lib/api.ts
git commit -m "feat(viewer): swap RunViewer to redesigned components (MetricsBoard/PipelineProgress/LineageTreeLive/EventTicker)"
```

---

### Task 19: End-to-end smoke (real LLM, opt-in)

**Files:**
- Create: `tests/integrations/test_agentic_selector_smoke.py`

- [ ] **Step 19.1: Write the smoke test**

Create `tests/integrations/test_agentic_selector_smoke.py`:

```python
"""End-to-end smoke for the agentic selector with a real LLM.

Skipped by default (slow + costs ~$0.30). Enable with:
    pytest tests/integrations/test_agentic_selector_smoke.py -v -m smoke
"""
from __future__ import annotations

import os
import sqlite3

import pytest

from escalon.introspect.agentic_selector import agentic_select_strategies
from escalon.loop.storage import init_schema

pytestmark = pytest.mark.smoke


@pytest.mark.asyncio
async def test_real_llm_humor_animals(tmp_path):
    if not os.environ.get("OPENROUTER_API_KEY"):
        pytest.skip("OPENROUTER_API_KEY not set")

    db = tmp_path / "smoke.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    emitted: list[tuple[str, dict]] = []
    result = await agentic_select_strategies(
        loop_id="smoke-1",
        iter_n=1,
        conn=conn,
        valid_block_ids={"block_0"},
        diagnosis_summary=(
            "root_cause: animal humor agent produces tired puns; "
            "council split on humor (4.2) vs originality (1.8); "
            "top_blame: ['block_0']"
        ),
        emit=lambda kind, data: emitted.append((kind, data)),
        env=dict(os.environ),
        step_budget=10,
    )

    # Verifies: at least 1 pick returned, terminating event seen
    assert len(result.picks) >= 1
    print(f"steps_used={result.steps_used}, tools={result.tools_called}")
    print(f"picks_breakdown={result.picks_kind_breakdown}")
    print(f"first pick: {result.picks[0]}")

    # Common-case sanity: at least one search tool was called
    search_tools = {"arxiv_search", "web_search", "github_code_search", "fetch_url"}
    assert any(t in result.tools_called for t in search_tools), (
        f"expected at least one search call, got: {result.tools_called}"
    )

    # Assert events of the right shape were emitted
    kinds = {k for k, _ in emitted}
    assert "selector_thought" in kinds or "discovery_started" in kinds, (
        f"expected discovery or thought events, got: {kinds}"
    )

    conn.close()
```

In `pyproject.toml` (or `pytest.ini`), ensure the `smoke` marker is registered. Run:

`grep -A 5 'markers' /Users/jollenshoulddai/Desktop/gamma/pyproject.toml`

If `markers = [...]` doesn't include `smoke`, add it. Otherwise the marker raises a warning. Add to the `[tool.pytest.ini_options]` section if missing:

```toml
markers = ["smoke: real-LLM end-to-end smoke tests, skip by default"]
```

- [ ] **Step 19.2: Run the smoke (opt-in)**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
uv run pytest tests/integrations/test_agentic_selector_smoke.py -v -m smoke -s
```

Expected: PASS within ~60s. Cost ~$0.30. The test prints what tools were called and the first pick.

- [ ] **Step 19.3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git add tests/integrations/test_agentic_selector_smoke.py pyproject.toml
git commit -m "test(integrations): real-LLM smoke for agentic selector"
```

---

### Task 20: Final verification — full pipeline run via API

**Files:** none (operational verification only)

- [ ] **Step 20.1: Start backend with discovery enabled**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
lsof -ti:8000 2>/dev/null | xargs -r kill -9 2>/dev/null
nohup bash -c 'set -a; source .env; set +a; export ESCALON_USE_MOCK_PIPELINE=0; export ESCALON_MAX_TOTAL_USD_PER_LOOP=4.0; export PYTHONPATH=src; .venv/bin/uvicorn escalon.api.main:app --port 8000 --host 127.0.0.1' > /tmp/escalon-uvicorn.log 2>&1 &
sleep 3
curl -sf http://127.0.0.1:8000/api/healthz
```

Expected: `{"status":"ok"}`

- [ ] **Step 20.2: Start frontend**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web
nohup npm run dev > /tmp/escalon-vite.log 2>&1 &
sleep 3
curl -sf http://localhost:5173/
```

Expected: HTTP 200.

- [ ] **Step 20.3: Run a full optimize loop on humor-bot via wizard**

Open `http://localhost:5173/runs/new`. Fill in:
- goal: optimize agent
- source tab: describe in words
- description: `a humor bot that tells jokes about animals`
- click expand → wait for tasks
- click next, wait for infer
- click next on rubric (accept default)
- add 2 calibration anchors
- click next
- max_iters=2, cost cap=2
- submit

Watch `/runs/{loop_id}`. Verify:
- `discovery_started` events appear in `EventTicker`
- `discovery_finding` events render as `PaperCard`s in `ResearchNotesRail`
- `selector_thought` events render as `SelectorThoughtCard`s
- `strategy_proposed` events render as `ProposalCard`s
- Lineage tree fills with variants
- Backend log (`tail -f /tmp/escalon-uvicorn.log`) shows GPT-5.5 tool calls

- [ ] **Step 20.4: Sanity-check telemetry**

```bash
sqlite3 /Users/jollenshoulddai/Desktop/gamma/escalon.sqlite \
  "SELECT iter_n, selector_steps_used, selector_tools_called_json FROM iterations WHERE loop_id='<LOOP_ID>'"
```

(replace `<LOOP_ID>` with the loop id from the wizard). Expected: rows showing `selector_steps_used` 1-10 and a JSON of tools called.

- [ ] **Step 20.5: Sanity-check proposal library**

```bash
sqlite3 /Users/jollenshoulddai/Desktop/gamma/escalon.sqlite \
  "SELECT loop_id, name, pick_count, win_count FROM proposal_library WHERE loop_id='<LOOP_ID>'"
```

Expected: rows for any compositions GPT-5.5 proposed during the run.

- [ ] **Step 20.6: Stop servers**

```bash
lsof -ti:8000 2>/dev/null | xargs -r kill -9 2>/dev/null
lsof -ti:5173 2>/dev/null | xargs -r kill -9 2>/dev/null
```

- [ ] **Step 20.7: Final commit (if any pending fixes from steps 20.3-20.5)**

If the manual smoke surfaced UI bugs (e.g., a card prop mismatch that tsc didn't catch), fix and commit. Otherwise no commit needed.

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git status   # should be clean
```

---

## Self-review

**Spec coverage check:**

| Spec section | Task |
|---|---|
| Q1 (autonomy = tool-calling) | Task 12 (loop driver) |
| Q2 (10 step budget) | Task 12 (DEFAULT_STEP_BUDGET); Task 13 (coercion test) |
| Q3 (compose-only) | Task 11 (validation rules) |
| Q4 (search + reflection + composition memory) | Tasks 7, 9, 10 |
| Q5 (picks + research_trace contract) | Task 11 (final_picks); Task 14 (telemetry persist) |
| Q6 (production RunViewer swap) | Task 18 |
| Q7 (council disagreement) | Tasks 3, 4 |
| Q8 (coerce on budget) | Tasks 12, 13 |
| Q9 (key-gated soft fallback) | Task 9 |
| Frontend SelectorThoughtCard | Tasks 15, 16, 17 |
| Frontend types | Task 6 |
| Backend events | Task 5 |
| Storage schema | Tasks 1, 2 |
| ProposalLibrary | Task 7 |
| LLMClient.complete_with_tools | Task 8 |
| End-to-end verification | Tasks 19, 20 |

All spec sections have at least one task. Some integration ambiguity remains in Task 14 around helper-name discovery — that step explicitly tells the engineer to inspect actual symbols, so it's a known unknown.

**Placeholder scan:** searched for "TBD", "TODO", "implement later", "appropriate", "as needed". No matches. Tasks that depend on undiscovered code (Task 2 step 1, Task 14 step 1) explicitly tell the engineer how to discover the missing info first.

**Type consistency:**
- `ToolCall` / `ToolCallResult` defined in Task 8, used in Task 12 ✓
- `ProposalRecord` / `ProposalLibrary` defined in Task 7, used in Task 10 (read tool) and Task 11 (propose tool) ✓
- `AtomicMove` / `ComposedPick` introduced in Task 14 (added if missing) and used in same task ✓
- `SelectorThoughtPayload` defined in Task 6, used in Task 15 ✓
- `agentic_select_strategies` signature defined in Task 12, called in Task 14 ✓
- Event kinds added in Task 5 (Python) match Task 6 (TypeScript) ✓

---

## Execution

Plan complete and saved to `docs/superpowers/plans/2026-04-26-agentic-research-selector.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?
