# Phase 12 — Bake-off Entry (T1.2 + T1.3 + T1.4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Light up the three "compare goal" cells of the v2 unified-entry grid (T1.2 intent→compare, T1.3 codebase→compare, T1.4 task list→compare) by extending `POST /api/bakeoffs` with a `source: "codebase" | "task_list" | "intent"` discriminator, adding a transient task-expansion endpoint, and shipping the compare-flow wizard branches inside `Start.tsx`.

**Architecture:** Three layered changes over existing infrastructure. (1) Backend extends `BakeoffCreateRequest` with a discriminated `source` field; the route fans out to one of three preparation paths — repo clone+propose (codebase, existing), pass-through (task_list, new), or LLM-expand (intent, new). A new `intent_expander.py` module wraps the LLM call. A new `/api/intake/expand-tasks` endpoint calls the expander without persisting a bake-off, used by the wizard preview. (2) Frontend grows `BakeoffCreateRequestV2` types + extended `lib/bakeoff.ts` client. (3) `Step0Picker` unlocks T1.2/T1.3/T1.4 cells; `Start.tsx` routes each pick into the right wizard branch (T1.3 redirects to existing `/bakeoff/new`, T1.2 + T1.4 are new compare branches inside `Start.tsx`). All bake-offs created from compare branches submit as `source="task_list"` and call `/run` from the wizard, then navigate to the existing `/bakeoff/:id` viewer (which works unchanged).

**Tech Stack:** Python 3.13, FastAPI, sqlite3 stdlib, Pydantic v2, OpenRouterClient (Sonnet for intent expansion), `pytest-asyncio` (already configured `asyncio_mode = "auto"`), `httpx`/`respx` (already in deps). React 18, TypeScript 5, react-router-dom 6, `@tanstack/react-query` 5.

**Spec reference:** `docs/superpowers/specs/2026-04-25-escalon-v2-redesign.md` §1 (input × goal grid: T1.2 / T1.3 / T1.4), §4.1 (per-branch wizard descriptions for compare cells), §4.12 (`POST /api/bakeoffs` source discriminator), §5 Example B (T1.4 walkthrough).

---

## Scope

**IN scope:**

- Backend `BakeoffCreateRequest` schema gains `source: "codebase" | "task_list" | "intent"` (back-compat: defaults to `"codebase"` when `repo_url`/`repo_path` is set without `source`).
- Backend `source="task_list"` path: pass-through user-supplied tasks; status flips to `"ready"` synchronously (no LLM round-trip).
- Backend `source="intent"` path: background LLM expansion; status flips to `"ready"` when expander returns.
- Backend new module `src/escalon/bakeoff/intent_expander.py` — single Sonnet `chat()` call returning a structured `{rubric, tasks}` payload.
- Backend new endpoint `POST /api/intake/expand-tasks` — transient (does not persist a bake-off) task expansion used by the T1.2 wizard preview step.
- Backend regression: existing `source="codebase"` flow keeps working unchanged.
- Frontend `Step0Picker` unlocks T1.2 / T1.3 / T1.4 cells.
- Frontend `/start` routes each (input, compare) pick into the appropriate flow.
- Wizard branches:
  - **T1.3 (codebase, compare):** `Start.tsx` redirects to existing `/bakeoff/new` (no rebuild). Existing wizard updated to send explicit `source: "codebase"`.
  - **T1.4 (task_list, compare):** new 2-step flow inside `Start.tsx` — paste tasks → models → submit (createBakeoff `source="task_list"` then `runBakeoff`).
  - **T1.2 (intent, compare):** new 3-step flow inside `Start.tsx` — describe + values → review LLM-proposed tasks (via `expand-tasks` endpoint) → models → submit (createBakeoff `source="task_list"` with only user-accepted tasks).
- Shared components: `ModelPicker` (multi-select w/ cost-tier badges), `TaskListInput` + parser, `wizard-state-compare.ts` (pure reducer + validators + payload builders).

**OUT of scope (defer to follow-up plans):**

- Calibration step in compare branches (spec §4.1 describes it as "optional"; defer).
- Compare-goal anchor inspector (existing `BakeoffMatrix` + `BakeoffCellDetail` already cover result inspection).
- T2 cells (agent JSON paste loop, agent JSON paste bake-off, task list optimize) — separate P13 plan.
- T3 cells (codebase optimize, code paste sandbox, codebase→agent extraction, D3 strategy synthesis) — separate later plan.
- Polish backlog from P10/P11 reviews (key stability, orphan loop, sidebar dedup, V-C calibration scores backend extension) — separate small-fixes plan.

**Test strategy:**

- **Backend TDD per task:** new tests under `tests/bakeoff/` and `tests/api/`. Existing fixture in `tests/bakeoff/conftest.py` (autouse, resets storage singleton + sets `OPENROUTER_API_KEY` placeholder) is reused — DO NOT duplicate. New tests use `TestClient(app)` from `escalon.api.main`.
- **Backend regression:** after each task, `uv run pytest tests -q` must keep ≥ baseline pass count (474 + new tests).
- **Frontend gates:** `npm run typecheck && npm run build` after each task. Pure-fn tests for parsers/validators co-located as `*.spec.ts` run via `node --import tsx --test path`. No vitest in this plan (matching P10/P11 convention).
- **Manual smoke (Phase 6):** `curl` for each of the three source paths + browser walk through `/start` → all three cells → matrix populates.

**Branch model:** all P12 work lands on a fresh worktree branch `escalon-v2-p12-bakeoff-entry` cut from `master`. Plan is purely additive — existing tests continue to pass.

---

## File Structure

### New backend files

| Path | Lines (approx) | Responsibility |
|---|---|---|
| `src/escalon/bakeoff/intent_expander.py` | 130 | `expand_intent_to_tasks(description, values_text?, n=8, client?, model?) -> list[BakeoffTask]` — single Sonnet `chat()` call producing structured `{rubric, tasks}`; falls back to a single placeholder task on parse failure. |
| `tests/bakeoff/test_api_source_discriminator.py` | 240 | TDD for the 3-source POST route + Pydantic validators (model_validator). |
| `tests/bakeoff/test_intent_expander.py` | 90 | Unit test for `expand_intent_to_tasks` with mocked `OpenRouterClient.chat`. |
| `tests/api/test_intake_expand_tasks.py` | 70 | TDD for `POST /api/intake/expand-tasks`. |

### Modified backend files

| Path | Why |
|---|---|
| `src/escalon/bakeoff/config.py` | Extend `BakeoffCreateRequest` with `source` literal + `tasks` (for task_list) + `description`/`values_text` (for intent); add `model_validator` enforcing source-specific field requirements. Add `BakeoffSource` Literal type alias. |
| `src/escalon/bakeoff/api.py` | `create_bakeoff` route fans out by `req.source`. Add new `_expand_intent_in_background` helper (mirrors existing `_propose_in_background`). Import `expand_intent_to_tasks`. |
| `src/escalon/api/intake.py` | Add `POST /api/intake/expand-tasks` endpoint (calls `expand_intent_to_tasks` from bakeoff module; no persistence). |

### New frontend files

| Path | Lines (approx) | Responsibility |
|---|---|---|
| `escalon-web/src/components/wizard/ModelPicker.tsx` | 130 | Reusable multi-select for OpenRouter models with cost-tier badges (cheap / mid / pricey). |
| `escalon-web/src/components/wizard/TaskListInput.tsx` | 90 | Render the textarea + counter + warnings. Imports `parseTaskBlob` from sibling parser file. |
| `escalon-web/src/components/wizard/TaskListInput.parser.ts` | 35 | Pure helper `parseTaskBlob(text) -> BakeoffTaskInput[]` (paste-blob → tasks with auto IDs + default rubric). |
| `escalon-web/src/components/wizard/TaskListInput.spec.ts` | 60 | Tests for `parseTaskBlob`. |
| `escalon-web/src/components/wizard/Step1IntentCompare.tsx` | 90 | (intent, compare) step 1 — describe + values textareas. |
| `escalon-web/src/components/wizard/Step2IntentTasks.tsx` | 180 | (intent, compare) step 2 — fires `api.expandTasks` on mount, renders proposed tasks, lets user toggle accepted. |
| `escalon-web/src/components/wizard/Step1TaskList.tsx` | 70 | (task_list, compare) step 1 — wraps `TaskListInput` with footer. |
| `escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx` | 130 | Final step shared by T1.2 + T1.4 — `ModelPicker` + evaluator radio + cost estimate + submit. |
| `escalon-web/src/components/wizard/wizard-state-compare.ts` | 220 | Pure reducer + validators + `buildBakeoffRequestForTaskList(state)` payload builder. |
| `escalon-web/src/components/wizard/wizard-state-compare.spec.ts` | 130 | Tests for reducer transitions, validators, payload shaping. |

### Modified frontend files

| Path | Why |
|---|---|
| `escalon-web/src/lib/types.ts` | Append `BakeoffSource`, `BakeoffCreateRequestV2`, `BakeoffTaskInput`, `ExpandTasksRequest`, `ExpandTasksResponse` types. |
| `escalon-web/src/lib/bakeoff.ts` | Update `createBakeoff` signature to `BakeoffCreateRequestV2`. Add `runBakeoff(id)` and `expandTasks(req)` helpers. |
| `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` | One-line back-compat: send `source: "codebase"` in the existing `createBakeoff` call. |
| `escalon-web/src/components/wizard/Step0Picker.tsx` | Set `enabled: true` on T1.2/T1.3/T1.4 cells; remove their `badge: "P12"` markers. |
| `escalon-web/src/routes/Start.tsx` | Add second reducer (`compareReducer`) alongside existing `wizardReducer`. Route step-0 picks into correct flow. T1.3 redirects to `/bakeoff/new`. T1.2 / T1.4 render their step components inline. |
| `escalon-web/src/design-system/cognition.css` | Append CSS rules for `.model-picker*`, `.task-review-row` (only if absent), already-existing `.btn-*` reused. |

### Untouched

`BakeoffViewer.tsx`, `BakeoffMatrix.tsx`, `BakeoffCellDetail.tsx`, `TaskReviewList.tsx`, all loop routes, all P10 wizard step components (`Step1Describe`, `Step2Examples`, `Step3Calibrate`, `Step4Confirm`), `wizard-state.ts` (the optimize reducer is left alone). `src/escalon/bakeoff/{explorer.py, proposer.py, runner.py, storage.py}` are untouched.

---

## Build Order

Phase 0 → Phase 1 backend (Tasks 1-4 sequential on `bakeoff/{config.py, api.py}` + new `intent_expander.py` + `intake.py`) → Phase 2 frontend types + client → Phase 3 shared components → Phase 4 wizard branches → Phase 5 Step0 unlock + Start.tsx routing → Phase 6 smoke.

Backend tasks 1→2→3→4 are sequential because they touch overlapping files. Tasks 6/7/8 (shared frontend components) are independently parallelizable — different files. Tasks 9 (T1.4 components) and 10 (T1.2 components) touch independent files — parallel-safe. Tasks 11 (Step0Picker) and 12 (Start.tsx) must be sequential (Task 12 imports the unlocked cells).

---

## Phase 0 — Worktree + branch setup

### Task 0: Create worktree

**Files:** none (git ops)

- [ ] **Step 1: Verify clean working tree on `master`**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git status --short
```

Expected: empty output (clean). If anything is dirty in `src/escalon/bakeoff/`, `src/escalon/api/intake.py`, `escalon-web/src/components/wizard/Step0Picker.tsx`, or `escalon-web/src/routes/Start.tsx`, stash before starting:

```bash
git stash push -m "pre-p12" -- src/escalon/bakeoff/ src/escalon/api/intake.py escalon-web/
```

- [ ] **Step 2: Create the worktree off master**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git worktree add /Users/jollenshoulddai/Desktop/escalon-p12 -b escalon-v2-p12-bakeoff-entry master
```

Expected: `Preparing worktree (new branch 'escalon-v2-p12-bakeoff-entry')` then `HEAD is now at <sha>`.

- [ ] **Step 3: Verify worktree state**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
git branch --show-current
git rev-parse HEAD
ls src/escalon/bakeoff/ escalon-web/src/components/wizard/
```

Expected:
- branch: `escalon-v2-p12-bakeoff-entry`
- HEAD matches `master` SHA from outside the worktree
- `src/escalon/bakeoff/` listing includes `api.py`, `config.py`, `explorer.py`, `proposer.py`, `runner.py`, `storage.py`
- `wizard/` listing includes `Step0Picker.tsx`, `Step1Describe.tsx`, etc. (P10 components present)

- [ ] **Step 4: Sync Python deps + verify baseline pytest**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
uv sync 2>&1 | tail -5
uv run pytest tests -q 2>&1 | tail -5
```

Expected: `474 passed, 1 skipped` (or whatever the master baseline is). If anything fails on master itself, fix-then-rebase before continuing — P12 is purely additive and shouldn't be debugging unrelated breakage.

- [ ] **Step 5: Install npm deps + verify frontend gates**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12/escalon-web
npm install 2>&1 | tail -3
npm run typecheck 2>&1 | tail -3
npm run build 2>&1 | tail -5
```

Expected: typecheck clean (no output), vite build prints `✓ built in <n>s`.

- [ ] **Step 6: No commit yet**

Phase 0 produces no code changes. Move on.

---

## Phase 1 — Backend source discriminator

Three backend tasks, each TDD-driven. Task 1 lays the schema. Task 2 wires `source="task_list"`. Task 3 builds the `intent_expander` module. Task 4 wires `source="intent"` and adds the transient `expand-tasks` endpoint.

### Task 1: Extend `BakeoffCreateRequest` with source discriminator

**Files:**
- Modify: `src/escalon/bakeoff/config.py`
- Test: `tests/bakeoff/test_api_source_discriminator.py` (CREATE)

- [ ] **Step 1: Inspect existing schema**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
sed -n '40,60p' src/escalon/bakeoff/config.py
```

Confirm `BakeoffCreateRequest(BaseModel)` has fields: `repo_url`, `repo_path`, `models`, `evaluator`, `max_tasks`. We're adding `source`, `tasks`, `description`, `values_text` and a `model_validator` that enforces source-specific requirements. We're also relaxing the implicit `repo_url XOR repo_path` requirement currently enforced inside the API route at `src/escalon/bakeoff/api.py:64`.

- [ ] **Step 2: Write the failing schema test**

Create `tests/bakeoff/test_api_source_discriminator.py`:

```python
"""POST /api/bakeoffs source discriminator (codebase | task_list | intent).
Spec §4.12. Phase 12 plan, task 1."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from escalon.api.main import app
from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffCreateRequest, BakeoffTask


@pytest.fixture
def client():
    return TestClient(app)


def _sample_task(idx: int) -> BakeoffTask:
    return BakeoffTask(
        id=f"t{idx}",
        title=f"sample task {idx}",
        task_type="creative",
        input=f"input {idx}",
        ideal_output=None,
        ideal_output_source="user",
        rubric=Rubric(criteria=[
            RubricCriterion(name="quality", description="overall", weight=1.0),
        ]),
        source_files=[],
        accepted=True,
    )


def test_codebase_source_accepts_repo_url():
    req = BakeoffCreateRequest(
        source="codebase",
        repo_url="https://github.com/owner/repo",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "codebase"


def test_task_list_source_accepts_tasks():
    req = BakeoffCreateRequest(
        source="task_list",
        tasks=[_sample_task(1)],
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "task_list"
    assert req.tasks is not None
    assert len(req.tasks) == 1


def test_intent_source_accepts_description():
    req = BakeoffCreateRequest(
        source="intent",
        description="generate dark humor jokes",
        values_text="brevity, no cruelty",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "intent"
    assert req.description == "generate dark humor jokes"


def test_codebase_without_repo_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="codebase",
            models=["openai/gpt-4o-mini"],
        )


def test_task_list_without_tasks_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="task_list",
            models=["openai/gpt-4o-mini"],
        )


def test_intent_without_description_fails_validation():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            source="intent",
            models=["openai/gpt-4o-mini"],
        )


def test_legacy_request_without_source_defaults_to_codebase():
    """Back-compat: existing /bakeoff/new clients submit without `source`.
    They send `repo_url`; we treat that as `source='codebase'` implicitly."""
    req = BakeoffCreateRequest(
        repo_url="https://github.com/owner/repo",
        models=["openai/gpt-4o-mini"],
    )
    assert req.source == "codebase"


def test_request_with_neither_source_nor_repo_fails():
    with pytest.raises(ValidationError):
        BakeoffCreateRequest(
            models=["openai/gpt-4o-mini"],
        )
```

- [ ] **Step 3: Run, confirm fail**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py -v
```

Expected: 8 failures — fields don't exist, no model_validator. Errors will mention `source`, `tasks`, `description`, `values_text` as unknown fields or no validator triggering.

- [ ] **Step 4: Update `BakeoffCreateRequest`**

Open `src/escalon/bakeoff/config.py`. Add `Literal` and `model_validator` to the imports near the top:

```python
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator
```

Then replace the existing `BakeoffCreateRequest` class (the last class in the file, currently around lines 47-52) with:

```python
BakeoffSource = Literal["codebase", "task_list", "intent"]


class BakeoffCreateRequest(BaseModel):
    """Body for POST /api/bakeoffs.

    Three source modes (spec §4.12):
      - "codebase": repo_url XOR repo_path required; tasks proposed by LLM
        from repo files (existing flow).
      - "task_list": user supplies `tasks` directly; bake-off lands at
        status="ready" synchronously.
      - "intent": user supplies `description` (+ optional values_text); LLM
        expands to tasks in a background task; status flips ready when done.

    `source` defaults to "codebase" if omitted AND repo_url/repo_path is set
    (back-compat for the legacy /bakeoff/new wizard). Otherwise required.
    """

    source: BakeoffSource | None = None
    repo_url: str | None = None
    repo_path: str | None = None
    tasks: list[BakeoffTask] | None = None
    description: str | None = None
    values_text: str | None = None
    models: list[str]
    evaluator: str | dict = "rubric"
    max_tasks: int = 30

    @model_validator(mode="after")
    def _validate_source_fields(self) -> "BakeoffCreateRequest":
        # Back-compat: source omitted + repo present => default to codebase.
        if self.source is None:
            if self.repo_url or self.repo_path:
                # Use object.__setattr__ since pydantic v2 frozen-by-default
                # for model fields after validation. Models are mutable here
                # by default, so plain assignment also works.
                self.source = "codebase"
            else:
                raise ValueError(
                    "source is required when no repo_url/repo_path is given"
                )
        if self.source == "codebase":
            if not (self.repo_url or self.repo_path):
                raise ValueError("source=codebase requires repo_url or repo_path")
        elif self.source == "task_list":
            if not self.tasks:
                raise ValueError("source=task_list requires tasks (non-empty list)")
        elif self.source == "intent":
            if not self.description:
                raise ValueError("source=intent requires description")
        return self
```

- [ ] **Step 5: Run, confirm pass**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py -v
```

Expected: 8 passed.

- [ ] **Step 6: Run full backend suite — confirm no regression**

```bash
uv run pytest tests -q 2>&1 | tail -5
```

Expected: 474 + 8 = 482 passed (1 skipped).

- [ ] **Step 7: Commit**

```bash
git add src/escalon/bakeoff/config.py tests/bakeoff/test_api_source_discriminator.py
git commit -m "feat(bakeoff): BakeoffCreateRequest source discriminator (codebase|task_list|intent)"
```

---

### Task 2: Wire `source="task_list"` in the route

**Files:**
- Modify: `src/escalon/bakeoff/api.py`
- Modify: `tests/bakeoff/test_api_source_discriminator.py` (append integration tests)

- [ ] **Step 1: Add the integration test**

Append to `tests/bakeoff/test_api_source_discriminator.py`:

```python
def test_post_task_list_creates_ready_bakeoff(client):
    res = client.post("/api/bakeoffs", json={
        "source": "task_list",
        "tasks": [
            _sample_task(1).model_dump(),
            _sample_task(2).model_dump(),
            _sample_task(3).model_dump(),
        ],
        "models": ["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"],
        "evaluator": "rubric",
    })
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "ready"
    bakeoff_id = body["id"]

    # GET should return tasks in the body (already persisted).
    get = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get.status_code == 200
    data = get.json()
    assert data["status"] == "ready"
    assert len(data["tasks"]) == 3
    assert data["tasks"][0]["id"] == "t1"
    assert data["models"] == ["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"]


def test_post_task_list_with_no_tasks_returns_422(client):
    """Validator rejection surfaces as 422 from FastAPI."""
    res = client.post("/api/bakeoffs", json={
        "source": "task_list",
        "tasks": [],
        "models": ["openai/gpt-4o-mini"],
    })
    assert res.status_code == 422


def test_post_legacy_codebase_path_still_works(client):
    """Pre-P12 callers send {repo_url, models, ...} without `source`. The
    back-compat path in BakeoffCreateRequest.model_validator must still allow
    this AND the codebase background task must still run."""
    from unittest.mock import AsyncMock, patch
    fake_tasks = [_sample_task(1)]
    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        res = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
        })
    assert res.status_code == 201
    body = res.json()
    # Status starts as "proposing"; FastAPI's TestClient runs background tasks
    # to completion before the with-block exits, so a follow-up GET sees "ready".
    assert body["status"] in {"proposing", "ready"}
```

- [ ] **Step 2: Run, confirm the new tests fail (the existing route doesn't fan out by source)**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py::test_post_task_list_creates_ready_bakeoff -v
```

Expected: HTTP 400 from the existing route's `if not req.repo_url and not req.repo_path: raise HTTPException(...)` — the route doesn't yet handle `source="task_list"`.

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py::test_post_task_list_with_no_tasks_returns_422 -v
```

Expected: this one already passes (Pydantic 422 from Task 1's validator). That's fine.

- [ ] **Step 3: Update the `create_bakeoff` route**

Open `src/escalon/bakeoff/api.py`. The current `@router.post("", status_code=201)` handler starts at line 60 and ends at line 80. Replace it with:

```python
@router.post("", status_code=201)
async def create_bakeoff(req: BakeoffCreateRequest, background_tasks: BackgroundTasks):
    """POST /api/bakeoffs — create a bake-off from one of three sources.

    Spec §4.12. Validation of source-specific fields happens in
    BakeoffCreateRequest.model_validator (see config.py).
    """
    storage = get_storage()
    bakeoff_id = f"bakeoff-{uuid.uuid4().hex[:12]}"

    if req.source == "codebase":
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=req.repo_url, repo_path=req.repo_path,
            models=req.models, evaluator=req.evaluator, status="proposing",
        )
        storage.insert_bakeoff(bakeoff)
        background_tasks.add_task(
            _propose_in_background, bakeoff_id, req.repo_url, req.repo_path, req.max_tasks,
        )
        return {"id": bakeoff_id, "status": "proposing"}

    if req.source == "task_list":
        # User supplied tasks directly. Persist and mark ready synchronously.
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=None, repo_path=None,
            models=req.models, evaluator=req.evaluator, status="ready",
        )
        storage.insert_bakeoff(bakeoff)
        storage.insert_tasks(bakeoff_id, req.tasks or [])
        return {"id": bakeoff_id, "status": "ready"}

    if req.source == "intent":
        # Wired in Task 4. Placeholder branch for now.
        raise HTTPException(
            status_code=501,
            detail="source=intent not yet wired (P12 task 4)",
        )

    # Should be unreachable — validator constrains source to the literal union.
    raise HTTPException(status_code=400, detail=f"unknown source: {req.source}")
```

The intent branch is left as a 501 placeholder; Task 4 wires the real handler. This keeps Task 2's commit small and lets us land the task_list path independently.

- [ ] **Step 4: Run task-list tests, confirm pass**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py::test_post_task_list_creates_ready_bakeoff \
              tests/bakeoff/test_api_source_discriminator.py::test_post_legacy_codebase_path_still_works \
              tests/bakeoff/test_api_source_discriminator.py::test_post_task_list_with_no_tasks_returns_422 \
              -v
```

Expected: 3 passed.

- [ ] **Step 5: Run full bake-off suite**

```bash
uv run pytest tests/bakeoff -q 2>&1 | tail -5
```

Expected: existing bake-off tests still pass (no regression).

- [ ] **Step 6: Commit**

```bash
git add src/escalon/bakeoff/api.py tests/bakeoff/test_api_source_discriminator.py
git commit -m "feat(bakeoff): handle source=task_list — pass-through user tasks"
```

---

### Task 3: `intent_expander.py` module + unit test

**Files:**
- Create: `src/escalon/bakeoff/intent_expander.py`
- Create: `tests/bakeoff/test_intent_expander.py`

- [ ] **Step 1: Write the unit test**

Create `tests/bakeoff/test_intent_expander.py`:

```python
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
```

- [ ] **Step 2: Run, confirm fail**

```bash
uv run pytest tests/bakeoff/test_intent_expander.py -v
```

Expected: ImportError (module doesn't exist).

- [ ] **Step 3: Create `intent_expander.py`**

Create `src/escalon/bakeoff/intent_expander.py`:

```python
"""LLM-based intent → task list expander.

Used by `POST /api/bakeoffs` when source="intent" (creates a bake-off in the
background) AND by `POST /api/intake/expand-tasks` (transient, no persistence)
when the wizard needs a preview list of tasks before final submission.

A single Sonnet call generates a small rubric (criteria + weights) AND a list
of `n` representative tasks for the described agent. Each task is shaped into
a `BakeoffTask`.

Spec §4.12. Mirrors the pattern of `src/escalon/intake/spec_inference.py`.
"""

from __future__ import annotations

import json
import logging
import uuid

from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffTask
from escalon.eval.openrouter_client import OpenRouterClient

log = logging.getLogger(__name__)

DEFAULT_MODEL = "anthropic/claude-sonnet-4-5"
DEFAULT_N_TASKS = 8

_PROMPT_TEMPLATE = """You are designing a benchmark for an AI agent. The user
described what they want the agent to do. Your job is to (a) propose a small
rubric of criteria that captures success for this kind of agent, and (b)
generate {n} representative tasks the agent should be able to handle. Each
task is one *input* the agent will see at runtime.

USER DESCRIPTION:
{description}

USER VALUES:
{values_text}

Output JSON ONLY in this schema:

{{
  "rubric": {{
    "criteria": [
      {{"name": "<short>", "description": "<one line>", "weight": <0..1>}}
    ]
  }},
  "tasks": [
    {{"title": "<short>", "input": "<the input the agent will see>", "ideal_output": null}}
  ]
}}

Constraints:
- 3-6 criteria. Weights should sum to ~1.0.
- Exactly {n} tasks. Each task `input` is a complete user-facing prompt.
- ideal_output is null unless you can produce one with high confidence.
- Output must be parseable JSON, no commentary.
"""


def _fallback_task(description: str) -> BakeoffTask:
    return BakeoffTask(
        id=f"intent-fallback-{uuid.uuid4().hex[:8]}",
        title="FALLBACK — manually edit me",
        task_type="creative",
        input=description or "(no description)",
        ideal_output=None,
        ideal_output_source="llm",
        rubric=Rubric(criteria=[
            RubricCriterion(name="quality", description="overall output quality", weight=1.0),
        ]),
        source_files=[],
        accepted=True,
    )


async def expand_intent_to_tasks(
    *,
    description: str,
    values_text: str | None,
    n: int = DEFAULT_N_TASKS,
    client: OpenRouterClient | None = None,
    model: str = DEFAULT_MODEL,
) -> list[BakeoffTask]:
    """Expand a free-text agent description into a benchmark task list.

    Returns a list of `BakeoffTask` ready to persist. On LLM/JSON failure or
    zero-task output, returns a single placeholder task with a generic
    "quality" rubric so the caller can still create the bake-off.
    """
    cli = client if client is not None else OpenRouterClient()
    prompt = _PROMPT_TEMPLATE.format(
        n=n,
        description=(description or "").strip() or "(no description provided)",
        values_text=(values_text or "").strip() or "(none specified)",
    )

    try:
        result = await cli.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048,
            temperature=0.3,
        )
        parsed = json.loads(result.content)
        rubric_payload = parsed["rubric"]
        tasks_payload = parsed["tasks"]
        rubric = Rubric(criteria=[
            RubricCriterion(**c) for c in rubric_payload["criteria"]
        ])
        out: list[BakeoffTask] = []
        for t in tasks_payload[:n]:
            out.append(BakeoffTask(
                id=f"intent-{uuid.uuid4().hex[:8]}",
                title=t["title"],
                task_type="creative",
                input=t["input"],
                ideal_output=t.get("ideal_output"),
                ideal_output_source="llm",
                rubric=rubric,
                source_files=[],
                accepted=True,
            ))
        if not out:
            raise ValueError("LLM returned zero tasks")
        return out
    except Exception as e:  # noqa: BLE001 — broad on purpose; we always fall back
        log.warning("intent_expander fell back to placeholder: %s", e)
        return [_fallback_task(description)]
```

- [ ] **Step 4: Run, confirm pass**

```bash
uv run pytest tests/bakeoff/test_intent_expander.py -v
```

Expected: 4 passed.

- [ ] **Step 5: Run full backend suite**

```bash
uv run pytest tests -q 2>&1 | tail -5
```

Expected: 482 + 4 = 486 passed.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/bakeoff/intent_expander.py tests/bakeoff/test_intent_expander.py
git commit -m "feat(bakeoff): intent_expander module — LLM expands description to tasks"
```

---

### Task 4: Wire `source="intent"` + add transient `/api/intake/expand-tasks`

**Files:**
- Modify: `src/escalon/bakeoff/api.py`
- Modify: `src/escalon/api/intake.py`
- Modify: `tests/bakeoff/test_api_source_discriminator.py` (append intent integration test)
- Create: `tests/api/test_intake_expand_tasks.py`

- [ ] **Step 1: Add the intent integration test (bake-off path)**

Append to `tests/bakeoff/test_api_source_discriminator.py`:

```python
def test_post_intent_kicks_off_expansion(client, monkeypatch):
    """source=intent triggers expand_intent_to_tasks in the background.
    We patch the expander to a fast fake so the test is deterministic."""

    fake_tasks = [_sample_task(1)]

    async def fake_expand(**kwargs):
        return fake_tasks

    monkeypatch.setattr(
        "escalon.bakeoff.api.expand_intent_to_tasks", fake_expand,
    )

    res = client.post("/api/bakeoffs", json={
        "source": "intent",
        "description": "tell short jokes",
        "values_text": "brevity",
        "models": ["openai/gpt-4o-mini"],
    })
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "proposing"
    bakeoff_id = body["id"]

    # FastAPI's TestClient flushes background tasks before the with-block
    # exits, so a follow-up GET should see status="ready" and tasks present.
    get = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get.status_code == 200
    data = get.json()
    assert data["status"] == "ready"
    assert len(data["tasks"]) == 1
    assert data["tasks"][0]["id"] == "t1"
```

- [ ] **Step 2: Run, confirm fail**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py::test_post_intent_kicks_off_expansion -v
```

Expected: 501 from the placeholder branch in Task 2.

- [ ] **Step 3: Add `_expand_intent_in_background` + replace the placeholder branch**

Open `src/escalon/bakeoff/api.py`. Add this import at the top with the other `escalon.bakeoff` imports (around line 13):

```python
from escalon.bakeoff.intent_expander import expand_intent_to_tasks
```

Add this helper function next to the existing `_propose_in_background` (insert it AFTER the existing function, around line 58):

```python
async def _expand_intent_in_background(
    bakeoff_id: str, description: str, values_text: str | None, max_tasks: int,
) -> None:
    """Background task: expand intent → tasks via LLM, persist, mark ready."""
    storage = get_storage()
    try:
        client = OpenRouterClient()
        tasks = await expand_intent_to_tasks(
            description=description,
            values_text=values_text,
            n=max_tasks,
            client=client,
        )
        storage.insert_tasks(bakeoff_id, tasks)
        storage.update_bakeoff_status(bakeoff_id, status="ready")
    except Exception as e:  # noqa: BLE001
        storage.update_bakeoff_status(bakeoff_id, status="error", error=str(e)[:500])
```

Then replace the `if req.source == "intent":` branch in `create_bakeoff` (currently the 501 placeholder from Task 2) with:

```python
    if req.source == "intent":
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=None, repo_path=None,
            models=req.models, evaluator=req.evaluator, status="proposing",
        )
        storage.insert_bakeoff(bakeoff)
        background_tasks.add_task(
            _expand_intent_in_background, bakeoff_id,
            req.description or "", req.values_text, req.max_tasks,
        )
        return {"id": bakeoff_id, "status": "proposing"}
```

- [ ] **Step 4: Run, confirm pass**

```bash
uv run pytest tests/bakeoff/test_api_source_discriminator.py::test_post_intent_kicks_off_expansion -v
```

Expected: 1 passed.

- [ ] **Step 5: Add `POST /api/intake/expand-tasks` endpoint test**

Create `tests/api/test_intake_expand_tasks.py`:

```python
"""POST /api/intake/expand-tasks — transient task expansion (no persistence).
Used by the T1.2 wizard preview to show LLM-proposed tasks before submission."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app
from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffTask


@pytest.fixture
def client():
    return TestClient(app)


def _fake_tasks() -> list[BakeoffTask]:
    return [
        BakeoffTask(
            id="t1", title="one", task_type="creative", input="i1",
            ideal_output=None, ideal_output_source="llm",
            rubric=Rubric(criteria=[
                RubricCriterion(name="q", description="x", weight=1.0),
            ]),
            source_files=[], accepted=True,
        ),
    ]


def test_expand_tasks_returns_inferred_tasks(client, monkeypatch):
    monkeypatch.setattr(
        "escalon.api.intake.expand_intent_to_tasks",
        AsyncMock(return_value=_fake_tasks()),
    )
    res = client.post("/api/intake/expand-tasks", json={
        "description": "tell jokes",
        "values_text": "brevity",
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert "tasks" in body
    assert len(body["tasks"]) == 1
    assert body["tasks"][0]["id"] == "t1"
    assert body["tasks"][0]["title"] == "one"


def test_expand_tasks_requires_description(client):
    res = client.post("/api/intake/expand-tasks", json={
        "values_text": "brevity",
    })
    assert res.status_code == 422


def test_expand_tasks_default_n(client, monkeypatch):
    """Default `n` is the expander's DEFAULT_N_TASKS (8)."""
    captured = {}

    async def fake(**kwargs):
        captured.update(kwargs)
        return _fake_tasks()

    monkeypatch.setattr("escalon.api.intake.expand_intent_to_tasks", fake)

    res = client.post("/api/intake/expand-tasks", json={
        "description": "x",
    })
    assert res.status_code == 200
    assert captured.get("n") == 8
```

- [ ] **Step 6: Run, confirm fail**

```bash
uv run pytest tests/api/test_intake_expand_tasks.py -v
```

Expected: 3 failures with 404 NOT FOUND or routing errors (endpoint doesn't exist).

- [ ] **Step 7: Add the endpoint**

Open `src/escalon/api/intake.py`. The file currently exposes `POST /api/intake/infer`. Add the new endpoint by appending these imports (at the top with the existing imports):

```python
from escalon.bakeoff.intent_expander import (
    DEFAULT_N_TASKS,
    expand_intent_to_tasks,
)
```

Add the request/response models near the existing `InferRequest`/`InferResponse` block:

```python
class ExpandTasksRequest(BaseModel):
    description: str = Field(..., description="user's free-text description")
    values_text: str | None = Field(None, description="optional V-A values")
    n: int | None = Field(None, description="task count; defaults to expander DEFAULT_N_TASKS")


class ExpandTasksResponse(BaseModel):
    tasks: list[dict]  # serialized BakeoffTask via .model_dump()
```

Add the route at the bottom of the file:

```python
@router.post("/expand-tasks", response_model=ExpandTasksResponse)
async def post_expand_tasks(req: ExpandTasksRequest = Body(...)) -> ExpandTasksResponse:
    """Transient task expansion — does NOT persist a bake-off.

    Used by the T1.2 (intent, compare) wizard preview to surface LLM-proposed
    tasks the user can accept/reject before the final bake-off submission.
    """
    n = req.n if req.n is not None else DEFAULT_N_TASKS
    tasks = await expand_intent_to_tasks(
        description=req.description,
        values_text=req.values_text,
        n=n,
    )
    return ExpandTasksResponse(tasks=[t.model_dump() for t in tasks])
```

- [ ] **Step 8: Run, confirm pass**

```bash
uv run pytest tests/api/test_intake_expand_tasks.py -v
```

Expected: 3 passed.

- [ ] **Step 9: Run full backend suite**

```bash
uv run pytest tests -q 2>&1 | tail -5
```

Expected: 486 + 1 (intent integration) + 3 (expand-tasks) = 490 passed (1 skipped).

- [ ] **Step 10: Commit**

```bash
git add src/escalon/bakeoff/api.py \
        src/escalon/api/intake.py \
        tests/bakeoff/test_api_source_discriminator.py \
        tests/api/test_intake_expand_tasks.py
git commit -m "feat(bakeoff,intake): source=intent + transient /api/intake/expand-tasks"
```

---

## Phase 2 — Frontend types + API client

### Task 5: Extend `lib/types.ts` + `lib/bakeoff.ts`

**Files:**
- Modify: `escalon-web/src/lib/types.ts`
- Modify: `escalon-web/src/lib/bakeoff.ts`
- Modify: `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` (one-line back-compat)

- [ ] **Step 1: Append types**

Open `escalon-web/src/lib/types.ts`. Append at the end of the file:

```typescript
// ── Phase 12 bake-off entry types ─────────────────────────────────

export type BakeoffSource = "codebase" | "task_list" | "intent";

export interface BakeoffTaskInput {
  id: string;
  title: string;
  task_type: string;
  input: string;
  ideal_output: string | null;
  ideal_output_source: "user" | "llm";
  rubric: { criteria: { name: string; description: string; weight: number }[] };
  source_files: string[];
  accepted: boolean;
}

export interface BakeoffCreateRequestV2 {
  source: BakeoffSource;
  models: string[];
  evaluator?: string | object;
  // codebase
  repo_url?: string;
  repo_path?: string;
  max_tasks?: number;
  // task_list
  tasks?: BakeoffTaskInput[];
  // intent
  description?: string;
  values_text?: string;
}

export interface ExpandTasksRequest {
  description: string;
  values_text?: string | null;
  n?: number | null;
}

export interface ExpandTasksResponse {
  tasks: BakeoffTaskInput[];
}
```

- [ ] **Step 2: Update `createBakeoff` + add `runBakeoff` + `expandTasks` in `lib/bakeoff.ts`**

Open `escalon-web/src/lib/bakeoff.ts`. Find the existing `createBakeoff` function (around line 47). Replace its declaration + body with:

```typescript
import type {
  BakeoffCreateRequestV2,
  ExpandTasksRequest,
  ExpandTasksResponse,
} from "./types";

export async function createBakeoff(
  req: BakeoffCreateRequestV2,
): Promise<{ id: string; status: BakeoffStatus }> {
  const resp = await fetch("/api/bakeoffs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(`createBakeoff: ${resp.status} ${await resp.text()}`);
  return resp.json();
}

export async function runBakeoff(id: string): Promise<{ id: string; status: BakeoffStatus }> {
  const resp = await fetch(`/api/bakeoffs/${id}/run`, { method: "POST" });
  if (!resp.ok) throw new Error(`runBakeoff: ${resp.status} ${await resp.text()}`);
  return resp.json();
}

export async function expandTasks(req: ExpandTasksRequest): Promise<ExpandTasksResponse> {
  const resp = await fetch(`/api/intake/expand-tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(`expandTasks: ${resp.status} ${await resp.text()}`);
  return resp.json();
}
```

The OLD `createBakeoff` accepted `{ repo_url?, repo_path?, models, evaluator?, max_tasks? }` directly. The new signature is the discriminated union. The existing `BakeoffWizard.tsx` (the old codebase wizard) needs a one-line back-compat fix in Step 3.

- [ ] **Step 3: Back-compat patch in `BakeoffWizard.tsx`**

Open `escalon-web/src/components/bakeoff/BakeoffWizard.tsx`. Find the call (around line 21):

```tsx
const body = await createBakeoff({ repo_url: repoUrl, models, evaluator });
```

Change it to:

```tsx
const body = await createBakeoff({ source: "codebase", repo_url: repoUrl, models, evaluator });
```

- [ ] **Step 4: Build gates**

```bash
cd escalon-web
npm run typecheck 2>&1 | tail -5
npm run build 2>&1 | tail -5
```

Expected: typecheck clean (no errors), `✓ built in <n>s`.

- [ ] **Step 5: Commit**

```bash
cd ..
git add escalon-web/src/lib/types.ts \
        escalon-web/src/lib/bakeoff.ts \
        escalon-web/src/components/bakeoff/BakeoffWizard.tsx
git commit -m "feat(types,api-client): BakeoffCreateRequestV2 + runBakeoff + expandTasks"
```

---

## Phase 3 — Shared wizard components

Three independent components. Tasks 6, 7, 8 can be implemented in any order; we sequence them here for clarity.

### Task 6: `ModelPicker` reusable component

**Files:**
- Create: `escalon-web/src/components/wizard/ModelPicker.tsx`
- Modify: `escalon-web/src/design-system/cognition.css`

- [ ] **Step 1: Check existing CSS for collisions**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
grep -nE '^\.model-picker' escalon-web/src/design-system/cognition.css | head -5
```

If anything matches, omit those rules from the append in Step 3. Otherwise proceed.

- [ ] **Step 2: Create the component**

Create `escalon-web/src/components/wizard/ModelPicker.tsx`:

```tsx
import { useEffect, useMemo } from "react";
import { useOpenRouterModels } from "../../lib/openrouter";

interface Props {
  selected: string[];
  onChange: (models: string[]) => void;
  curated?: string[];
}

const DEFAULT_CURATED = [
  "openai/gpt-4o-mini",
  "anthropic/claude-haiku-4.5",
  "anthropic/claude-sonnet-4-5",
  "meta-llama/llama-3.3-70b-instruct",
  "google/gemini-2.5-flash",
];

function tierFor(modelId: string): "cheap" | "mid" | "pricey" {
  if (modelId.includes("haiku") || modelId.includes("mini") || modelId.includes("flash")) return "cheap";
  if (modelId.includes("sonnet") || modelId.includes("70b")) return "mid";
  return "pricey";
}

export default function ModelPicker({ selected, onChange, curated }: Props) {
  const { data: catalog, isLoading } = useOpenRouterModels();

  const list = useMemo(() => {
    const ids = curated ?? DEFAULT_CURATED;
    if (!catalog) return ids.map((id) => ({ id }));
    const set = new Set(ids);
    return catalog.filter((m) => set.has(m.id));
  }, [catalog, curated]);

  // Auto-select the first 2 models on first render if nothing is selected.
  useEffect(() => {
    if (selected.length === 0 && list.length >= 2) {
      onChange(list.slice(0, 2).map((m) => m.id));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list]);

  function toggle(id: string) {
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  }

  return (
    <div className="model-picker">
      {isLoading && <div className="wizard-helper">loading model catalog…</div>}
      <div className="model-picker-grid">
        {list.map((m) => {
          const tier = tierFor(m.id);
          const checked = selected.includes(m.id);
          return (
            <label
              key={m.id}
              className={`model-picker-row ${checked ? "selected" : ""}`}
            >
              <input
                type="checkbox"
                checked={checked}
                onChange={() => toggle(m.id)}
              />
              <span className="model-picker-id">{m.id}</span>
              <span className={`model-picker-tier model-picker-tier-${tier}`}>{tier}</span>
            </label>
          );
        })}
      </div>
      <p className="wizard-helper">
        {selected.length} model{selected.length === 1 ? "" : "s"} selected.
        {selected.length < 2 && " pick at least 2 to make the matrix interesting."}
      </p>
    </div>
  );
}
```

- [ ] **Step 3: Append CSS**

Append to `escalon-web/src/design-system/cognition.css`:

```css
/* Phase 12 — ModelPicker */
.model-picker { margin: 12px 0; }
.model-picker-grid { display: flex; flex-direction: column; gap: 6px; }
.model-picker-row {
  display: grid; grid-template-columns: 24px 1fr 70px;
  align-items: center; gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border); border-radius: 4px;
  cursor: pointer; font-size: 13px;
}
.model-picker-row.selected { border-color: var(--color-accent); }
.model-picker-row input[type="checkbox"] { accent-color: var(--color-accent); }
.model-picker-id { font-family: var(--font-mono); }
.model-picker-tier {
  font-size: 10px; text-align: center; padding: 2px 6px; border-radius: 3px;
  text-transform: lowercase;
}
.model-picker-tier-cheap { background: color-mix(in srgb, #4caf50 25%, transparent); color: #4caf50; }
.model-picker-tier-mid { background: color-mix(in srgb, var(--color-accent) 25%, transparent); color: var(--color-accent); }
.model-picker-tier-pricey { background: color-mix(in srgb, #ffaa00 25%, transparent); color: #ffaa00; }
```

- [ ] **Step 4: Build gate**

```bash
cd escalon-web
npm run typecheck && npm run build 2>&1 | tail -3
```

- [ ] **Step 5: Commit**

```bash
cd ..
git add escalon-web/src/components/wizard/ModelPicker.tsx \
        escalon-web/src/design-system/cognition.css
git commit -m "feat(web): ModelPicker reusable component for compare branches"
```

---

### Task 7: `TaskListInput` + parser + tests

**Files:**
- Create: `escalon-web/src/components/wizard/TaskListInput.parser.ts`
- Create: `escalon-web/src/components/wizard/TaskListInput.spec.ts`
- Create: `escalon-web/src/components/wizard/TaskListInput.tsx`

- [ ] **Step 1: Create the parser**

Create `escalon-web/src/components/wizard/TaskListInput.parser.ts`:

```typescript
import type { BakeoffTaskInput } from "../../lib/types";

const DEFAULT_RUBRIC = {
  criteria: [
    { name: "quality", description: "overall output quality", weight: 1.0 },
  ],
};

/**
 * Parse a blank-line-separated blob of task inputs into BakeoffTaskInput rows.
 * Each non-empty entry becomes one task with auto-generated title and the
 * default "quality" rubric. Used by T1.4 paste path.
 */
export function parseTaskBlob(text: string): BakeoffTaskInput[] {
  return text
    .split(/\n\s*\n/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((input, i) => ({
      id: `task-${i + 1}`,
      title: input.length > 60 ? input.slice(0, 57) + "…" : input,
      task_type: "creative",
      input,
      ideal_output: null,
      ideal_output_source: "user" as const,
      rubric: DEFAULT_RUBRIC,
      source_files: [],
      accepted: true,
    }));
}
```

- [ ] **Step 2: Write the failing tests**

Create `escalon-web/src/components/wizard/TaskListInput.spec.ts`:

```typescript
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { parseTaskBlob } from "./TaskListInput.parser";

test("parseTaskBlob splits on blank lines and trims", () => {
  const text = "  task one  \n\n task two \n\n\ntask three\n";
  const out = parseTaskBlob(text);
  assert.equal(out.length, 3);
  assert.equal(out[0].input, "task one");
  assert.equal(out[1].input, "task two");
  assert.equal(out[2].input, "task three");
});

test("parseTaskBlob assigns sequential ids and shortens long titles", () => {
  const long = "x".repeat(80);
  const out = parseTaskBlob(`first\n\n${long}`);
  assert.equal(out[0].id, "task-1");
  assert.equal(out[1].id, "task-2");
  assert.equal(out[1].title.length, 60);
  assert.equal(out[1].input.length, 80);
});

test("parseTaskBlob returns [] for empty input", () => {
  assert.deepEqual(parseTaskBlob(""), []);
  assert.deepEqual(parseTaskBlob("   \n\n  \n"), []);
});

test("parseTaskBlob always assigns the default quality rubric", () => {
  const out = parseTaskBlob("a\n\nb");
  assert.equal(out[0].rubric.criteria[0].name, "quality");
  assert.equal(out[1].rubric.criteria.length, 1);
});

test("parseTaskBlob marks accepted=true and ideal_output_source='user'", () => {
  const out = parseTaskBlob("x");
  assert.equal(out[0].accepted, true);
  assert.equal(out[0].ideal_output_source, "user");
  assert.equal(out[0].ideal_output, null);
});
```

- [ ] **Step 3: Run, confirm pass**

```bash
cd escalon-web
node --import tsx --test src/components/wizard/TaskListInput.spec.ts
```

Expected: 5 passed (the parser already exists, so this should pass on first run).

- [ ] **Step 4: Create the component**

Create `escalon-web/src/components/wizard/TaskListInput.tsx`:

```tsx
import { useState } from "react";

import type { BakeoffTaskInput } from "../../lib/types";
import { parseTaskBlob } from "./TaskListInput.parser";

interface Props {
  initial: BakeoffTaskInput[];
  onChange: (tasks: BakeoffTaskInput[]) => void;
}

function tasksToText(rows: BakeoffTaskInput[]): string {
  return rows.map((r) => r.input).join("\n\n");
}

export default function TaskListInput({ initial, onChange }: Props) {
  const [text, setText] = useState(tasksToText(initial));

  function update(t: string) {
    setText(t);
    onChange(parseTaskBlob(t));
  }

  const parsed = parseTaskBlob(text);
  const tooFew = parsed.length < 2;

  return (
    <div className="field">
      <label className="field-label" htmlFor="task-list-input">
        tasks ({parsed.length})
      </label>
      <textarea
        id="task-list-input"
        className="textarea"
        rows={10}
        value={text}
        placeholder={
          "one task per blank-line-separated entry.\n" +
          "each entry is the literal prompt the agent will see.\n\n" +
          "Write a Python function that flattens a nested list\n\n" +
          "Summarize a Wikipedia article in 3 bullets\n\n" +
          "Generate a regex matching valid email addresses"
        }
        onChange={(e) => update(e.target.value)}
      />
      {tooFew && (
        <p className="wizard-helper" style={{ color: "#ffaa00" }}>
          recommend ≥2 tasks for a meaningful comparison.
        </p>
      )}
    </div>
  );
}
```

- [ ] **Step 5: Build gate**

```bash
npm run typecheck && npm run build 2>&1 | tail -3
```

- [ ] **Step 6: Commit**

```bash
cd ..
git add escalon-web/src/components/wizard/TaskListInput.parser.ts \
        escalon-web/src/components/wizard/TaskListInput.spec.ts \
        escalon-web/src/components/wizard/TaskListInput.tsx
git commit -m "feat(web): TaskListInput + parseTaskBlob (T1.4 paste path)"
```

---

### Task 8: `wizard-state-compare.ts` reducer + tests

**Files:**
- Create: `escalon-web/src/components/wizard/wizard-state-compare.ts`
- Create: `escalon-web/src/components/wizard/wizard-state-compare.spec.ts`

- [ ] **Step 1: Write failing tests**

Create `escalon-web/src/components/wizard/wizard-state-compare.spec.ts`:

```typescript
import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  buildBakeoffRequestForTaskList,
  compareReducer,
  initialCompareState,
  validateIntentStep1,
  validateIntentStep2,
  validateModelsStep,
  validateTaskListStep1,
} from "./wizard-state-compare";
import type { BakeoffTaskInput } from "../../lib/types";

function _task(id: string, accepted = true): BakeoffTaskInput {
  return {
    id,
    title: id,
    task_type: "creative",
    input: `input ${id}`,
    ideal_output: null,
    ideal_output_source: "user",
    rubric: { criteria: [{ name: "q", description: "", weight: 1 }] },
    source_files: [],
    accepted,
  };
}

test("initialCompareState defaults", () => {
  const s = initialCompareState();
  assert.equal(s.cell, "intent_compare");
  assert.equal(s.step, 1);
  assert.deepEqual(s.models, []);
  assert.equal(s.evaluator, "rubric");
  assert.equal(s.submitting, false);
  assert.deepEqual(s.tasks, []);
});

test("SET_CELL resets step to 1", () => {
  let s = initialCompareState();
  s = compareReducer(s, { type: "GOTO_STEP", step: 3 });
  assert.equal(s.step, 3);
  s = compareReducer(s, { type: "SET_CELL", cell: "task_list_compare" });
  assert.equal(s.cell, "task_list_compare");
  assert.equal(s.step, 1);
});

test("validateIntentStep1 requires non-empty description", () => {
  let s = initialCompareState();
  assert.equal(validateIntentStep1(s).ok, false);
  s = compareReducer(s, { type: "SET_DESCRIPTION", value: "  " });
  assert.equal(validateIntentStep1(s).ok, false);
  s = compareReducer(s, { type: "SET_DESCRIPTION", value: "tell jokes" });
  assert.equal(validateIntentStep1(s).ok, true);
});

test("validateIntentStep2 requires ≥1 accepted task", () => {
  let s = initialCompareState();
  s.tasks = [_task("a", false), _task("b", false)];
  assert.equal(validateIntentStep2(s).ok, false);
  s.tasks = [_task("a", true), _task("b", false)];
  assert.equal(validateIntentStep2(s).ok, true);
});

test("validateTaskListStep1 requires ≥1 task", () => {
  let s = initialCompareState();
  assert.equal(validateTaskListStep1(s).ok, false);
  s = compareReducer(s, { type: "SET_TASKS", tasks: [_task("t1")] });
  assert.equal(validateTaskListStep1(s).ok, true);
});

test("validateModelsStep requires ≥1 model", () => {
  let s = initialCompareState();
  assert.equal(validateModelsStep(s).ok, false);
  s = compareReducer(s, { type: "SET_MODELS", models: ["openai/gpt-4o-mini"] });
  assert.equal(validateModelsStep(s).ok, true);
});

test("TOGGLE_TASK_ACCEPTED flips accepted by id only", () => {
  let s = initialCompareState();
  s.tasks = [_task("a", true), _task("b", true)];
  s = compareReducer(s, { type: "TOGGLE_TASK_ACCEPTED", id: "a" });
  assert.equal(s.tasks[0].accepted, false);
  assert.equal(s.tasks[1].accepted, true);
});

test("buildBakeoffRequestForTaskList drops rejected tasks", () => {
  const s = initialCompareState();
  s.tasks = [_task("a", true), _task("b", false), _task("c", true)];
  s.models = ["m1", "m2"];
  s.evaluator = "council";
  const req = buildBakeoffRequestForTaskList(s);
  assert.equal(req.source, "task_list");
  assert.equal(req.tasks?.length, 2);
  assert.deepEqual(req.tasks?.map((t) => t.id), ["a", "c"]);
  assert.deepEqual(req.models, ["m1", "m2"]);
  assert.equal(req.evaluator, "council");
});

test("SUBMIT_START sets submitting flag and clears prior error", () => {
  let s = initialCompareState();
  s.submitError = "old failure";
  s = compareReducer(s, { type: "SUBMIT_START" });
  assert.equal(s.submitting, true);
  assert.equal(s.submitError, null);
});
```

- [ ] **Step 2: Run, confirm fail**

```bash
node --import tsx --test src/components/wizard/wizard-state-compare.spec.ts
```

Expected: import error.

- [ ] **Step 3: Create the reducer module**

Create `escalon-web/src/components/wizard/wizard-state-compare.ts`:

```typescript
import type {
  BakeoffCreateRequestV2,
  BakeoffTaskInput,
} from "../../lib/types";

export type CompareGoalCell = "intent_compare" | "task_list_compare" | "codebase_compare";

export type CompareEvaluator = "rubric" | "council";

export interface CompareWizardState {
  cell: CompareGoalCell;
  step: 1 | 2 | 3;
  // Step inputs (intent path)
  description: string;
  values_text: string;
  // Step inputs (task_list path) AND LLM-proposed tasks (intent path step 2)
  tasks: BakeoffTaskInput[];
  // Models step (shared)
  models: string[];
  evaluator: CompareEvaluator;
  // Submission state
  submitting: boolean;
  submitError: string | null;
}

export function initialCompareState(): CompareWizardState {
  return {
    cell: "intent_compare",
    step: 1,
    description: "",
    values_text: "",
    tasks: [],
    models: [],
    evaluator: "rubric",
    submitting: false,
    submitError: null,
  };
}

export type CompareAction =
  | { type: "SET_CELL"; cell: CompareGoalCell }
  | { type: "GOTO_STEP"; step: 1 | 2 | 3 }
  | { type: "SET_DESCRIPTION"; value: string }
  | { type: "SET_VALUES"; value: string }
  | { type: "SET_TASKS"; tasks: BakeoffTaskInput[] }
  | { type: "TOGGLE_TASK_ACCEPTED"; id: string }
  | { type: "SET_MODELS"; models: string[] }
  | { type: "SET_EVALUATOR"; evaluator: CompareEvaluator }
  | { type: "SUBMIT_START" }
  | { type: "SUBMIT_FAILURE"; reason: string };

export function compareReducer(s: CompareWizardState, a: CompareAction): CompareWizardState {
  switch (a.type) {
    case "SET_CELL":
      return { ...s, cell: a.cell, step: 1 };
    case "GOTO_STEP":
      return { ...s, step: a.step };
    case "SET_DESCRIPTION":
      return { ...s, description: a.value };
    case "SET_VALUES":
      return { ...s, values_text: a.value };
    case "SET_TASKS":
      return { ...s, tasks: a.tasks };
    case "TOGGLE_TASK_ACCEPTED":
      return {
        ...s,
        tasks: s.tasks.map((t) =>
          t.id === a.id ? { ...t, accepted: !t.accepted } : t,
        ),
      };
    case "SET_MODELS":
      return { ...s, models: a.models };
    case "SET_EVALUATOR":
      return { ...s, evaluator: a.evaluator };
    case "SUBMIT_START":
      return { ...s, submitting: true, submitError: null };
    case "SUBMIT_FAILURE":
      return { ...s, submitting: false, submitError: a.reason };
    default:
      return s;
  }
}

export interface ValidationResult {
  ok: boolean;
  reason?: string;
}

export function validateIntentStep1(s: CompareWizardState): ValidationResult {
  if (s.description.trim().length === 0) return { ok: false, reason: "describe the agent" };
  return { ok: true };
}

export function validateIntentStep2(s: CompareWizardState): ValidationResult {
  if (s.tasks.filter((t) => t.accepted).length === 0) {
    return { ok: false, reason: "accept ≥1 proposed task" };
  }
  return { ok: true };
}

export function validateTaskListStep1(s: CompareWizardState): ValidationResult {
  if (s.tasks.length === 0) return { ok: false, reason: "add ≥1 task" };
  return { ok: true };
}

export function validateModelsStep(s: CompareWizardState): ValidationResult {
  if (s.models.length === 0) return { ok: false, reason: "select ≥1 model" };
  return { ok: true };
}

/** Both T1.2 and T1.4 submit as task_list (T1.2 sends accepted-only). */
export function buildBakeoffRequestForTaskList(s: CompareWizardState): BakeoffCreateRequestV2 {
  return {
    source: "task_list",
    tasks: s.tasks.filter((t) => t.accepted),
    models: s.models,
    evaluator: s.evaluator,
  };
}
```

- [ ] **Step 4: Run tests, confirm pass**

```bash
node --import tsx --test src/components/wizard/wizard-state-compare.spec.ts
```

Expected: 9 passed.

- [ ] **Step 5: Build gate**

```bash
npm run typecheck && npm run build 2>&1 | tail -3
```

- [ ] **Step 6: Commit**

```bash
cd ..
git add escalon-web/src/components/wizard/wizard-state-compare.ts \
        escalon-web/src/components/wizard/wizard-state-compare.spec.ts
git commit -m "feat(web): wizard-state-compare reducer + validators + payload builder"
```

---

## Phase 4 — Wizard branches

### Task 9: T1.4 (task_list, compare) step components

**Files:**
- Create: `escalon-web/src/components/wizard/Step1TaskList.tsx`
- Create: `escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx`

- [ ] **Step 1: Create `Step1TaskList`**

Create `escalon-web/src/components/wizard/Step1TaskList.tsx`:

```tsx
import TaskListInput from "./TaskListInput";
import type { BakeoffTaskInput } from "../../lib/types";

interface Props {
  tasks: BakeoffTaskInput[];
  onTasks: (tasks: BakeoffTaskInput[]) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
}

export default function Step1TaskList({
  tasks, onTasks, onContinue, onBack, canContinue,
}: Props) {
  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">paste your task list</h1>
      <p className="wizard-sub">
        the prompts you want each model to handle. one per blank-line-separated
        entry. each entry is the literal input the agent receives.
      </p>

      <TaskListInput initial={tasks} onChange={onTasks} />

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Create `StepCompareModelsConfirm`**

Create `escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx`:

```tsx
import ModelPicker from "./ModelPicker";
import type { CompareEvaluator } from "./wizard-state-compare";

interface Props {
  models: string[];
  evaluator: CompareEvaluator;
  taskCount: number;
  submitting: boolean;
  submitError: string | null;
  canSubmit: boolean;
  onModels: (models: string[]) => void;
  onEvaluator: (evaluator: CompareEvaluator) => void;
  onSubmit: () => void;
  onBack: () => void;
}

export default function StepCompareModelsConfirm({
  models, evaluator, taskCount,
  submitting, submitError, canSubmit,
  onModels, onEvaluator, onSubmit, onBack,
}: Props) {
  const cells = taskCount * models.length;
  const perCell = evaluator === "council" ? 0.05 : 0.005;
  const estCost = (cells * perCell).toFixed(2);

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">pick models</h1>
      <p className="wizard-sub">
        each model runs every task. winner = highest mean score per task.
      </p>

      <ModelPicker selected={models} onChange={onModels} />

      <div className="field">
        <label className="field-label">evaluator</label>
        <div className="radio-row">
          {(["rubric", "council"] as const).map((mode) => (
            <label key={mode} className="radio-pill">
              <input
                type="radio"
                name="evaluator"
                checked={evaluator === mode}
                onChange={() => onEvaluator(mode)}
              />
              <span>
                {mode}
                {mode === "rubric" ? " (cheap)" : " (lower variance)"}
              </span>
            </label>
          ))}
        </div>
      </div>

      <p className="wizard-helper">
        {taskCount} task{taskCount === 1 ? "" : "s"} × {models.length} model
        {models.length === 1 ? "" : "s"} = {cells} cells. estimated cost: ${estCost}.
      </p>

      {submitError && (
        <p className="wizard-helper" style={{ color: "#ff5a5a", marginTop: 12 }}>
          submit failed: {submitError}
        </p>
      )}

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" disabled={submitting} onClick={onBack}>
          ← back
        </button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canSubmit || submitting}
          onClick={onSubmit}
        >
          {submitting ? "starting…" : "start bake-off ▸"}
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Build gate**

```bash
cd escalon-web
npm run typecheck && npm run build 2>&1 | tail -3
```

- [ ] **Step 4: Commit**

```bash
cd ..
git add escalon-web/src/components/wizard/Step1TaskList.tsx \
        escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx
git commit -m "feat(web): T1.4 step components — paste tasks + shared models/confirm"
```

---

### Task 10: T1.2 (intent, compare) step components

**Files:**
- Create: `escalon-web/src/components/wizard/Step1IntentCompare.tsx`
- Create: `escalon-web/src/components/wizard/Step2IntentTasks.tsx`
- Modify: `escalon-web/src/design-system/cognition.css` (append `.task-review-*` rules if absent)

- [ ] **Step 1: Create `Step1IntentCompare`**

Create `escalon-web/src/components/wizard/Step1IntentCompare.tsx`:

```tsx
interface Props {
  description: string;
  valuesText: string;
  onDescription: (v: string) => void;
  onValues: (v: string) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
}

export default function Step1IntentCompare({
  description, valuesText,
  onDescription, onValues,
  onContinue, onBack, canContinue,
}: Props) {
  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">describe what you want to compare</h1>
      <p className="wizard-sub">
        plain language. we'll have an LLM propose representative tasks. you
        review and accept the ones you want, then we run the matrix.
      </p>

      <div className="field">
        <label className="field-label" htmlFor="ic-desc">
          description <span className="required">*</span>
        </label>
        <textarea
          id="ic-desc"
          className="textarea"
          rows={5}
          value={description}
          placeholder="I want to compare models on writing dark humor jokes…"
          onChange={(e) => onDescription(e.target.value)}
        />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="ic-values">
          what do you value most? (optional)
        </label>
        <textarea
          id="ic-values"
          className="textarea"
          rows={3}
          value={valuesText}
          placeholder="e.g. brevity, no cruelty, no telegraphed punchlines"
          onChange={(e) => onValues(e.target.value)}
        />
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
        >
          propose tasks →
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Create `Step2IntentTasks`**

Create `escalon-web/src/components/wizard/Step2IntentTasks.tsx`:

```tsx
import { useEffect, useRef, useState } from "react";

import { expandTasks } from "../../lib/bakeoff";
import type { BakeoffTaskInput } from "../../lib/types";

interface Props {
  description: string;
  valuesText: string;
  tasks: BakeoffTaskInput[];
  onTasks: (tasks: BakeoffTaskInput[]) => void;
  onToggleAccepted: (id: string) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
  validationReason?: string;
}

export default function Step2IntentTasks({
  description, valuesText, tasks,
  onTasks, onToggleAccepted,
  onContinue, onBack, canContinue, validationReason,
}: Props) {
  const fired = useRef(false);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">(
    tasks.length > 0 ? "ready" : "idle",
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (fired.current) return;
    if (tasks.length > 0) {
      // User came back — reuse already-fetched tasks.
      setStatus("ready");
      return;
    }
    fired.current = true;
    runExpand();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function runExpand() {
    setStatus("loading");
    setError(null);
    try {
      const res = await expandTasks({
        description,
        values_text: valuesText || null,
      });
      onTasks(res.tasks);
      setStatus("ready");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setStatus("error");
    }
  }

  function retry() {
    fired.current = false;
    runExpand();
  }

  if (status === "loading") {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">proposing tasks…</h1>
        <p className="wizard-sub">an LLM is reading your description and generating representative tasks.</p>
        <div className="spinner" aria-busy="true" />
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">task expansion failed</h1>
        <p className="wizard-sub" style={{ color: "#ff5a5a" }}>{error}</p>
        <div className="wizard-footer">
          <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
          <button type="button" className="btn-primary" onClick={retry}>retry</button>
        </div>
      </div>
    );
  }

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">review proposed tasks</h1>
      <p className="wizard-sub">
        toggle the tasks you want in the bake-off. the matrix runs across all
        accepted ones × your picked models.
      </p>

      <div className="task-review-list">
        {tasks.map((t) => (
          <label key={t.id} className={`task-review-row ${t.accepted ? "accepted" : "rejected"}`}>
            <input
              type="checkbox"
              checked={t.accepted}
              onChange={() => onToggleAccepted(t.id)}
            />
            <div>
              <div className="task-review-title">{t.title}</div>
              <div className="task-review-input">{t.input}</div>
            </div>
          </label>
        ))}
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
          title={canContinue ? undefined : validationReason}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Append CSS for task review (collision-check first)**

```bash
grep -nE '^\.task-review-' escalon-web/src/design-system/cognition.css | head -5
```

If anything matches, omit the colliding rules. Otherwise append to `escalon-web/src/design-system/cognition.css`:

```css
/* Phase 12 — task review list (T1.2 step 2) */
.task-review-list { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; }
.task-review-row {
  display: grid; grid-template-columns: 24px 1fr;
  gap: 10px; padding: 8px 12px;
  border: 1px solid var(--color-border); border-radius: 4px;
  cursor: pointer; align-items: start;
}
.task-review-row.rejected { opacity: 0.45; }
.task-review-row input[type="checkbox"] { accent-color: var(--color-accent); margin-top: 4px; }
.task-review-title { font-size: 13px; font-weight: 500; }
.task-review-input { font-size: 12px; color: var(--color-text-muted); margin-top: 4px; }
```

- [ ] **Step 4: Build gate**

```bash
npm run typecheck && npm run build 2>&1 | tail -3
```

- [ ] **Step 5: Commit**

```bash
cd ..
git add escalon-web/src/components/wizard/Step1IntentCompare.tsx \
        escalon-web/src/components/wizard/Step2IntentTasks.tsx \
        escalon-web/src/design-system/cognition.css
git commit -m "feat(web): T1.2 step components — describe + LLM-task review"
```

---

## Phase 5 — Step 0 unlock + `Start.tsx` routing

### Task 11: Unlock T1.2/T1.3/T1.4 cells in `Step0Picker`

**Files:**
- Modify: `escalon-web/src/components/wizard/Step0Picker.tsx`

- [ ] **Step 1: Inspect current CELLS array**

```bash
sed -n '10,20p' escalon-web/src/components/wizard/Step0Picker.tsx
```

Confirm shape: `{ input, goal, label, enabled, badge? }`. The cells T1.2/T1.3/T1.4 are currently `enabled: false, badge: "P12"`.

- [ ] **Step 2: Update CELLS**

Open `escalon-web/src/components/wizard/Step0Picker.tsx`. Replace the `CELLS: Cell[]` constant with:

```typescript
const CELLS: Cell[] = [
  { input: "intent", goal: "optimize", label: "intent → optimize", enabled: true },
  { input: "intent", goal: "compare", label: "intent → compare", enabled: true },
  { input: "codebase", goal: "compare", label: "codebase → compare", enabled: true },
  { input: "task_list", goal: "compare", label: "task list → compare", enabled: true },
  { input: "agent", goal: "optimize", label: "agent JSON → optimize", enabled: false, badge: "T2" },
];
```

- [ ] **Step 3: Build gate (Start.tsx still routes only the optimize path; the new cells will dispatch but render nothing until Task 12 lands)**

```bash
cd escalon-web
npm run typecheck && npm run build 2>&1 | tail -3
```

Expected: clean. The cells are now selectable in the picker; the optimize path still works; the new cells will appear blank until Task 12. (Hold the commit — bundle with Task 12 to keep the branch green at every commit.)

- [ ] **Step 4: Don't commit yet — proceed to Task 12 and bundle commits**

---

### Task 12: Route compare cells in `Start.tsx`

**Files:**
- Modify: `escalon-web/src/routes/Start.tsx`

- [ ] **Step 1: Inspect current Start.tsx structure**

```bash
sed -n '1,30p' escalon-web/src/routes/Start.tsx
wc -l escalon-web/src/routes/Start.tsx
```

Confirm the file imports the optimize-flow components (`Step0Picker`, `Step1Describe`, `Step2Examples`, `Step3Calibrate`, `Step4Confirm`) and `wizardReducer`/`initialWizardState`. We'll add a parallel `compareReducer` and route step-0 picks into the right flow.

- [ ] **Step 2: Replace `Start.tsx` body**

Replace the entire content of `escalon-web/src/routes/Start.tsx` with:

```tsx
import { useReducer } from "react";
import { useNavigate } from "react-router-dom";

import Step0Picker from "../components/wizard/Step0Picker";
import Step1Describe from "../components/wizard/Step1Describe";
import Step2Examples from "../components/wizard/Step2Examples";
import Step3Calibrate from "../components/wizard/Step3Calibrate";
import Step4Confirm from "../components/wizard/Step4Confirm";
import Step1IntentCompare from "../components/wizard/Step1IntentCompare";
import Step2IntentTasks from "../components/wizard/Step2IntentTasks";
import Step1TaskList from "../components/wizard/Step1TaskList";
import StepCompareModelsConfirm from "../components/wizard/StepCompareModelsConfirm";
import {
  buildLoopConfigFromWizard,
  initialWizardState,
  validateStep1,
  validateStep3,
  validateStep4,
  wizardReducer,
} from "../components/wizard/wizard-state";
import {
  buildBakeoffRequestForTaskList,
  compareReducer,
  initialCompareState,
  validateIntentStep1,
  validateIntentStep2,
  validateModelsStep,
  validateTaskListStep1,
} from "../components/wizard/wizard-state-compare";
import type { CompareGoalCell } from "../components/wizard/wizard-state-compare";
import { api } from "../lib/api";
import { createBakeoff, runBakeoff } from "../lib/bakeoff";

type Cell = "none" | "optimize" | "intent_compare" | "codebase_compare" | "task_list_compare";

function classifyCell(input: string, goal: string): CompareGoalCell | "optimize" | "none" {
  if (input === "intent" && goal === "optimize") return "optimize";
  if (input === "intent" && goal === "compare") return "intent_compare";
  if (input === "codebase" && goal === "compare") return "codebase_compare";
  if (input === "task_list" && goal === "compare") return "task_list_compare";
  return "none";
}

export default function Start() {
  const [optS, optDispatch] = useReducer(wizardReducer, undefined, initialWizardState);
  const [cmpS, cmpDispatch] = useReducer(compareReducer, undefined, initialCompareState);
  const navigate = useNavigate();

  const cell: Cell = optS.step === 0
    ? "none"
    : (classifyCell(optS.input, optS.goal) as Cell);

  return (
    <main className="wizard-shell">
      <header className="wizard-progress">
        <span className={`wizard-dot ${optS.step >= 0 ? "active" : ""}`}>start</span>
        {cell === "optimize" && (
          <>
            <span className={`wizard-dot ${optS.step >= 1 ? "active" : ""}`}>describe</span>
            <span className={`wizard-dot ${optS.step >= 2 ? "active" : ""}`}>examples</span>
            <span className={`wizard-dot ${optS.step >= 3 ? "active" : ""}`}>calibrate</span>
            <span className={`wizard-dot ${optS.step >= 4 ? "active" : ""}`}>confirm</span>
          </>
        )}
        {cell === "task_list_compare" && (
          <>
            <span className={`wizard-dot ${cmpS.step >= 1 ? "active" : ""}`}>tasks</span>
            <span className={`wizard-dot ${cmpS.step >= 2 ? "active" : ""}`}>models</span>
          </>
        )}
        {cell === "intent_compare" && (
          <>
            <span className={`wizard-dot ${cmpS.step >= 1 ? "active" : ""}`}>describe</span>
            <span className={`wizard-dot ${cmpS.step >= 2 ? "active" : ""}`}>review tasks</span>
            <span className={`wizard-dot ${cmpS.step >= 3 ? "active" : ""}`}>models</span>
          </>
        )}
      </header>

      {/* Step 0 — picker */}
      {optS.step === 0 && (
        <Step0Picker
          selected={{ input: optS.input, goal: optS.goal }}
          onPick={(input, goal) => {
            optDispatch({ type: "SET_INPUT_GOAL", input, goal });
            // T1.3 (codebase, compare): redirect to existing codebase wizard.
            if (input === "codebase" && goal === "compare") {
              navigate("/bakeoff/new");
            }
          }}
          onContinue={() => optDispatch({ type: "GOTO_STEP", step: 1 })}
        />
      )}

      {/* (intent, optimize) — existing 4-step flow from P10 */}
      {cell === "optimize" && optS.step === 1 && (
        <Step1Describe
          description={optS.description}
          valuesText={optS.values_text}
          onDescription={(v) => optDispatch({ type: "SET_DESCRIPTION", value: v })}
          onValues={(v) => optDispatch({ type: "SET_VALUES_TEXT", value: v })}
          onContinue={() => optDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateStep1(optS).ok}
        />
      )}
      {cell === "optimize" && optS.step === 2 && (
        <Step2Examples
          initialGood={optS.good_examples}
          initialBad={optS.bad_examples}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 1 })}
          onContinue={(good, bad) => {
            optDispatch({ type: "SET_GOOD_EXAMPLES", value: good });
            optDispatch({ type: "SET_BAD_EXAMPLES", value: bad });
            optDispatch({ type: "GOTO_STEP", step: 3 });
          }}
        />
      )}
      {cell === "optimize" && optS.step === 3 && (() => {
        const v = validateStep3(optS);
        return (
          <Step3Calibrate
            state={optS}
            onInferStart={() => optDispatch({ type: "INFER_START" })}
            onInferSuccess={(payload) => optDispatch({ type: "INFER_SUCCESS", payload })}
            onInferFailure={(reason) => optDispatch({ type: "INFER_FAILURE", reason })}
            onSetRubric={(rubric) => optDispatch({ type: "SET_RUBRIC", rubric })}
            onSetCalibration={(rows) => optDispatch({ type: "SET_CALIBRATION", rows })}
            onBack={() => optDispatch({ type: "GOTO_STEP", step: 2 })}
            onContinue={() => optDispatch({ type: "GOTO_STEP", step: 4 })}
            canContinue={v.ok}
            validationReason={v.reason}
          />
        );
      })()}
      {cell === "optimize" && optS.step === 4 && optS.spec && optS.rubric && (() => {
        const v = validateStep4(optS);
        return (
          <Step4Confirm
            name={optS.name}
            rows={optS.input_rows}
            spec={optS.spec}
            advanced={optS.advanced}
            budget={optS.budget}
            submitting={optS.submitting}
            submitError={optS.submitError}
            canSubmit={v.ok}
            onName={(value) => optDispatch({ type: "SET_NAME", value })}
            onRows={(rows) => optDispatch({ type: "SET_INPUT_ROWS", rows })}
            onSpecField={(key, value) => optDispatch({ type: "SET_SPEC_FIELD", key, value } as never)}
            onAdvanced={(advanced) => optDispatch({ type: "SET_ADVANCED", advanced })}
            onBudget={(budget) => optDispatch({ type: "SET_BUDGET", budget })}
            onBack={() => optDispatch({ type: "GOTO_STEP", step: 3 })}
            onSubmit={async () => {
              optDispatch({ type: "SUBMIT_START" });
              try {
                const cfg = buildLoopConfigFromWizard(optS);
                const { loop_id } = await api.createLoop(cfg);
                await api.startLoop(loop_id);
                navigate(`/loops/${loop_id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                optDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}

      {/* (task_list, compare) — T1.4 */}
      {cell === "task_list_compare" && cmpS.step === 1 && (
        <Step1TaskList
          tasks={cmpS.tasks}
          onTasks={(tasks) => cmpDispatch({ type: "SET_TASKS", tasks })}
          onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateTaskListStep1(cmpS).ok}
        />
      )}
      {cell === "task_list_compare" && cmpS.step === 2 && (() => {
        const v = validateModelsStep(cmpS);
        return (
          <StepCompareModelsConfirm
            models={cmpS.models}
            evaluator={cmpS.evaluator}
            taskCount={cmpS.tasks.length}
            submitting={cmpS.submitting}
            submitError={cmpS.submitError}
            canSubmit={v.ok}
            onModels={(models) => cmpDispatch({ type: "SET_MODELS", models })}
            onEvaluator={(evaluator) => cmpDispatch({ type: "SET_EVALUATOR", evaluator })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 1 })}
            onSubmit={async () => {
              cmpDispatch({ type: "SUBMIT_START" });
              try {
                const req = buildBakeoffRequestForTaskList(cmpS);
                const { id } = await createBakeoff(req);
                await runBakeoff(id);
                navigate(`/bakeoff/${id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                cmpDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}

      {/* (intent, compare) — T1.2 */}
      {cell === "intent_compare" && cmpS.step === 1 && (
        <Step1IntentCompare
          description={cmpS.description}
          valuesText={cmpS.values_text}
          onDescription={(v) => cmpDispatch({ type: "SET_DESCRIPTION", value: v })}
          onValues={(v) => cmpDispatch({ type: "SET_VALUES", value: v })}
          onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateIntentStep1(cmpS).ok}
        />
      )}
      {cell === "intent_compare" && cmpS.step === 2 && (() => {
        const v = validateIntentStep2(cmpS);
        return (
          <Step2IntentTasks
            description={cmpS.description}
            valuesText={cmpS.values_text}
            tasks={cmpS.tasks}
            onTasks={(tasks) => cmpDispatch({ type: "SET_TASKS", tasks })}
            onToggleAccepted={(id) => cmpDispatch({ type: "TOGGLE_TASK_ACCEPTED", id })}
            onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 3 })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 1 })}
            canContinue={v.ok}
            validationReason={v.reason}
          />
        );
      })()}
      {cell === "intent_compare" && cmpS.step === 3 && (() => {
        const v = validateModelsStep(cmpS);
        return (
          <StepCompareModelsConfirm
            models={cmpS.models}
            evaluator={cmpS.evaluator}
            taskCount={cmpS.tasks.filter((t) => t.accepted).length}
            submitting={cmpS.submitting}
            submitError={cmpS.submitError}
            canSubmit={v.ok}
            onModels={(models) => cmpDispatch({ type: "SET_MODELS", models })}
            onEvaluator={(evaluator) => cmpDispatch({ type: "SET_EVALUATOR", evaluator })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
            onSubmit={async () => {
              cmpDispatch({ type: "SUBMIT_START" });
              try {
                const req = buildBakeoffRequestForTaskList(cmpS);
                const { id } = await createBakeoff(req);
                await runBakeoff(id);
                navigate(`/bakeoff/${id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                cmpDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}
    </main>
  );
}
```

- [ ] **Step 3: Build gate**

```bash
cd escalon-web
npm run typecheck && npm run build 2>&1 | tail -5
```

Expected: typecheck clean, vite build prints `✓ built in <n>s`.

- [ ] **Step 4: Run all wizard pure-fn tests to confirm no break**

```bash
node --import tsx --test \
  src/components/wizard/wizard-state.spec.ts \
  src/components/wizard/Step2Examples.spec.ts \
  src/components/wizard/Step4Confirm.spec.ts \
  src/components/wizard/wizard-state-compare.spec.ts \
  src/components/wizard/TaskListInput.spec.ts \
  2>&1 | tail -8
```

Expected: total ~25 tests pass.

- [ ] **Step 5: Commit Task 11 + 12 together**

```bash
cd ..
git add escalon-web/src/components/wizard/Step0Picker.tsx \
        escalon-web/src/routes/Start.tsx
git commit -m "feat(web): unlock T1.2/T1.3/T1.4 picker cells + Start.tsx routing"
```

---

## Phase 6 — End-to-end smoke

### Task 13: Manual smoke verification

**Files:** none (verification only)

- [ ] **Step 1: Run the backend**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
uv run uvicorn escalon.api.main:app --reload --port 8000
```

Leave running.

- [ ] **Step 2: Run the frontend (separate terminal)**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12/escalon-web
npm run dev
```

Note the Vite-printed dev URL (typically `http://localhost:5173`).

- [ ] **Step 3: T1.4 (task_list, compare) — curl smoke**

```bash
curl -s -X POST http://localhost:8000/api/bakeoffs \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "task_list",
    "tasks": [
      {"id":"t1","title":"flatten","task_type":"creative","input":"Write a Python function that flattens a nested list","ideal_output":null,"ideal_output_source":"user","rubric":{"criteria":[{"name":"correctness","description":"runs","weight":1.0}]},"source_files":[],"accepted":true},
      {"id":"t2","title":"summarize","task_type":"creative","input":"Summarize a Wikipedia article in 3 bullets","ideal_output":null,"ideal_output_source":"user","rubric":{"criteria":[{"name":"faithfulness","description":"no hallucination","weight":1.0}]},"source_files":[],"accepted":true}
    ],
    "models": ["openai/gpt-4o-mini","anthropic/claude-haiku-4.5"],
    "evaluator": "rubric"
  }'
```

Expected: `{"id":"bakeoff-...","status":"ready"}`. Capture the id; then:

```bash
BAKEOFF_ID=<paste-id>
curl -s "http://localhost:8000/api/bakeoffs/${BAKEOFF_ID}" | python -m json.tool | head -40
```

Expected: status=ready, 2 tasks present.

- [ ] **Step 4: T1.4 (task_list, compare) — UI walk-through**

1. Navigate to `http://localhost:5173/start`
2. Pick `task list → compare` cell → click `continue →`
3. Paste 2-3 task entries, blank-line-separated; counter shows the count
4. Click `continue →` → models step appears
5. Pick 2 models (defaults are auto-selected); leave evaluator=rubric
6. Click `start bake-off ▸` → browser navigates to `/bakeoff/<id>`
7. `BakeoffMatrix` view starts populating as cells complete

Expected: matrix visible within ~30s; `/api/bakeoffs/<id>` shows status transition `ready → running → complete`.

- [ ] **Step 5: T1.2 (intent, compare) — UI walk-through**

1. From `/start`, pick `intent → compare`
2. Step 1: type `"I want to compare models on writing dark humor jokes"` and values `"brevity, no cruelty"`
3. Click `propose tasks →` → spinner appears while LLM expands
4. Tasks render (5-8 of them) with checkboxes; toggle off any you don't want
5. Click `continue →` → models step
6. Pick 2 models → click `start bake-off ▸`
7. Browser navigates to `/bakeoff/<id>`; matrix populates with the accepted tasks × picked models

If the LLM call fails (no OPENROUTER_API_KEY, network), Step 2 shows the error path with a `retry` button — verify that path also works.

- [ ] **Step 6: T1.3 (codebase, compare) — redirect smoke**

1. From `/start`, pick `codebase → compare` cell
2. Browser should navigate immediately to `/bakeoff/new`
3. Existing wizard renders; submit a small public repo (e.g. `https://github.com/octocat/Hello-World`) with 2 cheap models
4. Verify the wizard ends up at `/bakeoff/<id>` and the matrix runs (this is the existing P11/pre-P12 behavior; we just verify P12 didn't break it)

DevTools → Network tab: confirm the submit POST sends `source: "codebase"` (Task 5 back-compat).

- [ ] **Step 7: Backend regression sweep**

```bash
cd /Users/jollenshoulddai/Desktop/escalon-p12
uv run pytest tests -q 2>&1 | tail -5
```

Expected: ≥ 490 passed (1 skipped). 474 master baseline + 8 (schema) + 3 (task_list) + 4 (intent_expander) + 1 (intent integration) + 3 (expand-tasks endpoint) = 493.

- [ ] **Step 8: Frontend regression — full pure-fn test sweep + production build**

```bash
cd escalon-web
node --import tsx --test \
  src/lib/api.spec.ts \
  src/components/wizard/wizard-state.spec.ts \
  src/components/wizard/Step2Examples.spec.ts \
  src/components/wizard/Step4Confirm.spec.ts \
  src/components/wizard/wizard-state-compare.spec.ts \
  src/components/wizard/TaskListInput.spec.ts \
  2>&1 | tail -10
npm run build 2>&1 | tail -5
```

Expected: ~28 pass total (15 from P10 + 9 wizard-state-compare + 5 TaskListInput parser + 4 Step4Confirm). Build prints `✓ built in <n>s`.

- [ ] **Step 9: Final commit (optional smoke artifacts only — typically nothing)**

```bash
cd ..
git status
```

Expected: clean. If smoke surfaced a one-line nit (CSS tweak, helper text), commit it now with a descriptive message.

- [ ] **Step 10: Push the branch**

```bash
git push -u origin escalon-v2-p12-bakeoff-entry
```

Expected: branch pushed; CI (if configured) starts.

---

## Where this plan ends, and what comes next

After P12, the v2 unified-entry grid has all four T1 cells live:

| Input ↓ / Goal → | optimize | compare |
|---|---|---|
| **intent** | ✅ T1.1 (P10/P11) | ✅ T1.2 (P12) |
| **codebase** | T3 (deferred) | ✅ T1.3 (P12) |
| **task list** | T2.4 (P13) | ✅ T1.4 (P12) |
| **agent** | T2.1 (P13) | T2.2 (P13) |

**This plan does NOT yet cover:**

| Phase | What it adds | Follow-up plan |
|---|---|---|
| **P13** T2 cells | agent JSON paste loop (T2.1), agent JSON paste bake-off (T2.2), task list optimize (T2.4) | `2026-05-05-escalon-v2-p13-t2-cells.md` |
| **P14** T3 cells | codebase optimize, code paste sandbox, codebase→agent extraction, **D3 strategy synthesis** (LLM writes new strategy code, validates in Modal sandbox, persists to library) | `2026-05-06-escalon-v2-p14-t3-deferred.md` |
| **Polish backlog** | key={i} → stable IDs (rubric/cal rows), orphan loop on submit failure, dual sidebar entries, aria-labels using index, V-C calibration scores backend extension, council `anchors_used` indices, generic CSS class collision risk | `2026-05-04-escalon-v2-polish-backlog.md` |
| **Compare-cell calibration** | Optional calibration step in compare branches (spec §4.1 calls it "optional"; defer for now) | folded into the polish-backlog plan |

**Recommended execution rhythm:** ship P12 end-to-end, manually smoke-test all three cells via UI, address polish-backlog wins if time allows, then queue P13.

---

## Self-Review

**Spec coverage for this plan's scope:**

| Spec section | Tasks covering it |
|---|---|
| §1 grid: T1.2/T1.3/T1.4 cells | Tasks 11 (Step0Picker unlock) + 12 (Start.tsx routing) |
| §4.1 (intent, compare) branch | Tasks 10 (Step1IntentCompare + Step2IntentTasks) + 12 (route + submit) |
| §4.1 (codebase, compare) branch — "rewire existing flow" | Task 12 (redirect to /bakeoff/new) + Task 5 (BakeoffWizard sends source="codebase") |
| §4.1 (task list, compare) branch | Tasks 9 (Step1TaskList + StepCompareModelsConfirm) + 12 (route + submit) |
| §4.12 source discriminator | Tasks 1 (BakeoffCreateRequest schema) + 2 (task_list path) + 3 (intent_expander) + 4 (intent path + expand-tasks endpoint) |
| §5 Example B (T1.4 walkthrough) | Task 13 step 4 (smoke for the Example B scenario) |
| Calibration step in compare | **Out of scope** — defer per Scope section |
| Compare-goal anchor inspector | **Out of scope** — existing matrix + cell detail covers it |
| Default evaluator switching | Task 9 (StepCompareModelsConfirm exposes rubric/council radio) |
| §4.12 `tasks: list[BakeoffTask]` direct shape | Task 1 (Pydantic field) + Task 9 (frontend BakeoffTaskInput type) |

**Placeholder scan:** searched plan body for "TBD", "TODO", "implement later", "fill in", "similar to", "appropriate". The only forward-references are explicit out-of-scope markers in Scope and self-review tables. Every code-step contains the actual code.

**Type consistency check:**
- `BakeoffSource` (frontend) ↔ `BakeoffSource` Literal (backend) — same union: `"codebase" | "task_list" | "intent"`.
- `BakeoffCreateRequestV2` (frontend) ↔ `BakeoffCreateRequest` (backend Pydantic) — same fields: `source`, `repo_url`, `repo_path`, `tasks`, `description`, `values_text`, `models`, `evaluator`, `max_tasks`. Validator drives the runtime invariant on backend; the frontend type is structurally permissive (all source-conditional fields optional) and relies on the backend to reject malformed combinations.
- `BakeoffTaskInput` (frontend) ↔ `BakeoffTask` (backend Pydantic) — same field names + types: `id`, `title`, `task_type`, `input`, `ideal_output`, `ideal_output_source`, `rubric` (criteria array), `source_files`, `accepted`. Backend `BakeoffTask` uses Pydantic `Rubric` model; frontend uses plain interface — wire-compatible.
- `CompareWizardState`, `CompareAction`, `CompareEvaluator`, `CompareGoalCell` — defined in `wizard-state-compare.ts` (Task 8); used in `Step1IntentCompare`/`Step2IntentTasks`/`Step1TaskList`/`StepCompareModelsConfirm` (Tasks 9-10) and `Start.tsx` (Task 12).
- `parseTaskBlob` (Task 7) returns `BakeoffTaskInput[]` — directly accepted by `Step1TaskList.onTasks` and stored in `compareReducer` via `SET_TASKS`.
- `expand_intent_to_tasks` (Task 3) returns `list[BakeoffTask]` — directly inserted via `storage.insert_tasks` (Task 4 background path) AND via `.model_dump()` for the JSON response (Task 4 expand-tasks endpoint). The serialized shape matches `BakeoffTaskInput` so frontend's `expandTasks` typing aligns.
- `OpenRouterClient.chat()` signature in Task 3: `chat(*, model, messages, max_tokens, temperature) -> ChatResult` — matches existing `src/escalon/eval/openrouter_client.py`. Mock setup in tests uses `MagicMock` + `_chat_returning(content)` helper that returns a `ChatResult`-shaped object.
- Reducer dispatch types in `Start.tsx` (Task 12) match the action union in `wizard-state-compare.ts` (Task 8) exactly: every dispatched `{ type, ... }` literal has a matching variant.

**Bite-sized check:** 13 tasks (0-13). Each task has 4-10 numbered steps. Each step is one mechanical action (write file, run command, commit) with average 2-5 minutes per step. The heaviest task (12, Start.tsx) has its full body inline because the file is replaced wholesale rather than patched.

**Smoke-gate visibility:** Phase 6 Task 13 has explicit step-by-step UI smoke for all three cells (T1.2, T1.3, T1.4) plus curl probes for the backend's three source paths plus regression sweeps.

**Branch isolation:** worktree `escalon-p12` on fresh branch off master. Backend tests (P9 D2 discovery, etc. on master) are untouched. Frontend changes scoped to `escalon-web/src/components/wizard/` (new + modified Step0Picker), `escalon-web/src/routes/Start.tsx` (replace body), `escalon-web/src/lib/{bakeoff.ts, types.ts}` (extend), `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` (one-line back-compat). Backend changes scoped to `src/escalon/bakeoff/{config.py, api.py, intent_expander.py}` (new + modified) and `src/escalon/api/intake.py` (new endpoint).

---

**Plan complete.** Saved to `docs/superpowers/plans/2026-05-04-escalon-v2-p12-bakeoff-entry.md`.

**Two execution options:**

1. **Subagent-Driven (recommended)** — Fresh subagent per task + two-stage review per task (spec compliance → code quality). Use `superpowers:subagent-driven-development`.
2. **Inline Execution** — Execute tasks in this session via `superpowers:executing-plans`, batch execution with checkpoints for review.

**Which approach?**
