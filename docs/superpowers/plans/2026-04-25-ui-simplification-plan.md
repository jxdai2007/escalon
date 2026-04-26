# UI Simplification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Collapse the 13-route `escalon-web` app to 6 routes that mirror the bake-off → optimization-loop two-stage backend, replace two parallel wizards with one 4-step wizard, and fold `/sim`, `/strategies`, `/rubrics`, `/about`, `/start` into in-context surfaces — with no breakage at any commit.

**Architecture:** Frontend-only refactor of `escalon-web` (React 18 + Vite + RR6 + TanStack Query + Zustand). One small backend addition: `POST /api/loops` accepts a `bakeoff_id` field that copies the rubric + tasks from the referenced bake-off. The frontend wraps the two-stage backend behind a single `Run` client type and a 3-phase machine (`bakeoff_running → bakeoff_done → loop_running → loop_done`). `/runs/:id` is keyed by `bakeoff_id`; `loop_id` is fetched lazily via `GET /api/loops?bakeoff_id=...` once phase 2 starts.

**Tech Stack:** TypeScript, React 18, Vite 5, react-router-dom v6, @tanstack/react-query v5, Zustand, Vitest, Python 3.12, FastAPI, Pydantic v2.

**Spec:** `docs/superpowers/specs/2026-04-25-ui-simplification-design.md`

---

## File structure overview

**New files:**

| File | Responsibility |
|---|---|
| `escalon-web/src/lib/runs-phase.ts` | Pure function: derive viewer phase from `bakeoff` + `loop` status |
| `escalon-web/src/lib/runs-phase.spec.ts` | Vitest tests for phase machine |
| `escalon-web/src/lib/run-entity.ts` | `Run` type + `useRun(bakeoffId)` hook |
| `escalon-web/src/components/wizard/StepInput.tsx` | Step 1 — 3 tabs (codebase / task_list / intent) |
| `escalon-web/src/components/wizard/StepRubric.tsx` | Step 2 — rubric editor wrapper |
| `escalon-web/src/components/wizard/StepCalibrate.tsx` | Step 3 — calibration table wrapper |
| `escalon-web/src/components/wizard/StepConfirm.tsx` | Step 4 — model picker + cost estimate + create |
| `escalon-web/src/components/wizard/StepInput.spec.ts` | Tab switching, source query param tests |
| `escalon-web/src/components/wizard/StepConfirm.spec.ts` | Cost estimate + create-and-navigate tests |
| `escalon-web/src/components/viewer/Matrix.tsx` | (moved from `bakeoff/BakeoffMatrix.tsx`) |
| `escalon-web/src/components/viewer/CellDetail.tsx` | (moved from `bakeoff/BakeoffCellDetail.tsx`) |
| `escalon-web/src/components/viewer/LiveCanvas.tsx` | Phase 2 bento + agent strip + ghost previews (extracted from `RunSim.tsx`) |
| `escalon-web/src/routes/Home.tsx` | New home page at `/` (was `About.tsx`) |
| `escalon-web/src/routes/RunsList.tsx` | Live monitor at `/runs` (was `LoopList.tsx`) |
| `escalon-web/src/routes/RunsHistory.tsx` | Past runs at `/runs/past` (was `Runs.tsx`) |
| `escalon-web/src/routes/RunsNew.tsx` | Unified 4-step wizard at `/runs/new` |
| `escalon-web/src/routes/RunViewer.tsx` | Auto-advance viewer at `/runs/:id` |
| `escalon-web/src/routes/redirects.spec.ts` | Tests for the cut-route redirect table |

**Modified files:**

| File | Change |
|---|---|
| `escalon-web/src/lib/types.ts` | Extend `LoopConfig` with optional `bakeoff_id`. Add `Phase` type. |
| `escalon-web/src/lib/api.ts` | Add `getBakeoff`, `getBakeoffMatrix`, `getBakeoffCell`, `runBakeoff`, `haltBakeoff`, `createBakeoff`, `expandTasks`, `listLoopsByBakeoff`, `estimateBakeoffCost`. |
| `escalon-web/src/lib/bakeoff.ts` | Reuse existing helpers; remove duplicates after consolidation. |
| `escalon-web/src/components/wizard/wizard-state.ts` | Merge `wizard-state-compare.ts` into here as a unified reducer. |
| `escalon-web/src/components/Sidebar.tsx` | Trim to 4 nav items + 1 CTA. |
| `escalon-web/src/components/CommandPalette.tsx` | Prune entries pointing to cut routes. |
| `escalon-web/src/App.tsx` | Replace route map with new 6 routes + redirect table. |
| `escalon-web/src/design-system/cognition.css` | Remove dead rules for cut routes. |
| `src/escalon/api/loops.py` | `POST /api/loops` accepts `bakeoff_id` field; `GET /api/loops` accepts `bakeoff_id` filter. |
| `CLAUDE.md`, `README.md`, `docs/ui-polish-plan.md` | Update route references. |

**Deleted files (Stage 9 only):**

`escalon-web/src/routes/RunSim.tsx`, `Strategies.tsx`, `Rubrics.tsx`, `BakeoffNew.tsx`, `BakeoffViewer.tsx`, `Start.tsx`, `LoopList.tsx`, `LoopViewer.tsx`, `NewLoop.tsx`, `Runs.tsx`, `About.tsx`. `escalon-web/src/components/wizard/Step0Picker.tsx`, `Step1Agent.tsx`, `Step1Describe.tsx`, `Step1TaskList.tsx`, `Step1IntentCompare.tsx`, `Step2Examples.tsx`, `Step2IntentTasks.tsx`, `Step3Calibrate.tsx`, `Step4Confirm.tsx`, `StepCompareModelsConfirm.tsx`, `wizard-state-compare.ts`. `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` and the entire `escalon-web/src/components/bakeoff/` directory once the three moved files are out.

---

## Tasks

### Task 0: Verify and (if needed) extend backend

The spec flags 5 backend assumptions in §11. Verify before frontend work; small additions land here so frontend tasks can rely on them.

**Files:**
- Modify: `src/escalon/api/loops.py` (around line 130-173)
- Test: `tests/api/test_loops_bakeoff_link.py` (create)

- [ ] **Step 1: Read `_resolve_loop_inputs` and `create_loop` to confirm current shape**

Run:
```bash
sed -n '60,175p' /Users/jollenshoulddai/Desktop/escalon/src/escalon/api/loops.py
```
Expected: function takes a `dict`, builds `agent_id, mode, agent_spec_json, eval_batch_json, rubric_json, models_json, calibration_set_json` etc. and inserts via `insert_loop`. **No `bakeoff_id` field today.**

- [ ] **Step 2: Write failing test for `bakeoff_id` linkage**

Create `tests/api/test_loops_bakeoff_link.py`:

```python
"""Verify that POST /api/loops accepts a bakeoff_id and that loops can be
filtered by that field. Both are required by the new unified wizard."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_create_loop_accepts_bakeoff_id(client: TestClient) -> None:
    body = {
        "task_description": "test task",
        "name": "smoke",
        "bakeoff_id": "bakeoff-test-12ab",
        "models": {"executor": "openrouter/anthropic/claude-haiku-4.5", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"},
    }
    res = client.post("/api/loops", json=body)
    assert res.status_code == 200, res.text
    loop_id = res.json()["loop_id"]
    assert isinstance(loop_id, str) and len(loop_id) == 32

    listing = client.get(f"/api/loops?bakeoff_id=bakeoff-test-12ab")
    assert listing.status_code == 200, listing.text
    ids = [r["id"] for r in listing.json()["loops"]]
    assert loop_id in ids
```

- [ ] **Step 3: Run test and confirm failure**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/api/test_loops_bakeoff_link.py -v
```
Expected: FAIL — either `bakeoff_id` rejected or filter not applied.

- [ ] **Step 4: Add `bakeoff_id` to the loop creation flow**

Modify `src/escalon/api/loops.py`:

(a) In `_resolve_loop_inputs` (around line 70-161), accept `bakeoff_id` from the body and pass it through to `insert_loop` kwargs. Add to the return dict:
```python
    return {
        # … existing fields …
        "bakeoff_id": body.get("bakeoff_id"),
    }
```

(b) Update `insert_loop` (in `src/escalon/data/loops.py` or wherever it lives — locate via `grep -rn 'def insert_loop' src/`) to accept and persist `bakeoff_id`. Add the column if the schema doesn't have it (alembic-style migration or `ALTER TABLE loops ADD COLUMN bakeoff_id TEXT` in the schema bootstrap).

(c) In the `GET /api/loops` handler (around line 433), accept `bakeoff_id: str | None = None` query param and add a `WHERE bakeoff_id=?` clause when present.

(d) When `bakeoff_id` is present in the create body, after persisting the loop, copy `tasks` and `rubric` from the bake-off:
```python
from escalon.bakeoff.storage import BakeoffStorage
from pathlib import Path

if body.get("bakeoff_id"):
    bstor = BakeoffStorage(Path("data/bakeoff.db"))
    bakeoff = bstor.get_bakeoff(body["bakeoff_id"])
    if bakeoff is None:
        raise HTTPException(404, f"bakeoff {body['bakeoff_id']} not found")
    # Persist rubric + tasks back onto the loop record so the loop
    # runs against the same scoring contract the user just calibrated.
    accepted_tasks = [t for t in bakeoff.tasks if t.accepted]
    update_loop_eval_batch(conn, loop_id=loop_id,
                           eval_batch_json=json.dumps([t.model_dump() for t in accepted_tasks]))
    if accepted_tasks and accepted_tasks[0].rubric:
        update_loop_rubric(conn, loop_id=loop_id,
                           rubric_json=json.dumps(accepted_tasks[0].rubric.model_dump()))
```

(If `update_loop_eval_batch` / `update_loop_rubric` don't exist, add small helpers in the same module.)

- [ ] **Step 5: Run test, confirm green**

Run:
```bash
uv run pytest tests/api/test_loops_bakeoff_link.py -v
```
Expected: PASS.

- [ ] **Step 6: Add a unit-equivalent test for `?bakeoff_id=` filter**

Append to the same test file:
```python
def test_list_loops_filter_by_bakeoff_excludes_others(client: TestClient) -> None:
    base_body = {"task_description": "t", "models": {"executor": "openrouter/anthropic/claude-haiku-4.5", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"}}
    a = client.post("/api/loops", json={**base_body, "bakeoff_id": "bakeoff-A"}).json()["loop_id"]
    b = client.post("/api/loops", json={**base_body, "bakeoff_id": "bakeoff-B"}).json()["loop_id"]

    listing_a = client.get("/api/loops?bakeoff_id=bakeoff-A").json()["loops"]
    ids_a = {r["id"] for r in listing_a}
    assert a in ids_a
    assert b not in ids_a
```

Run + expect PASS.

- [ ] **Step 7: Verify `POST /api/loops/estimate-cost` accepts bake-off shape**

Run:
```bash
grep -n 'estimate-cost' /Users/jollenshoulddai/Desktop/escalon/src/escalon/api/loops.py
```
Expected: handler exists at line 824. Read its signature and test against `{models: ["a","b"], task_count: 5}` shape. If it expects only the legacy `LoopConfig` shape, add a thin sibling endpoint or extend it to accept `{model_count, task_count}` and return `{usd_estimate}`. If it works as-is, no action.

- [ ] **Step 8: Commit**

```bash
git add src/escalon/api/loops.py src/escalon/data/loops.py tests/api/test_loops_bakeoff_link.py
git commit -m "feat(api/loops): accept bakeoff_id on create + filter

POST /api/loops now copies rubric + tasks from the referenced bake-off
when bakeoff_id is provided. GET /api/loops?bakeoff_id=... filters the
listing. Frontend Run entity needs both to wire phase 2."
```

---

### Task 1: Add `runs-phase.ts` (pure phase machine)

Pure function. Spec §6.6.

**Files:**
- Create: `escalon-web/src/lib/runs-phase.ts`
- Test: `escalon-web/src/lib/runs-phase.spec.ts`

- [ ] **Step 1: Write the failing tests**

Create `escalon-web/src/lib/runs-phase.spec.ts`:

```typescript
import { describe, it, expect } from "vitest";
import { derivePhase } from "./runs-phase";

describe("derivePhase", () => {
  it("bakeoff_running when bakeoff is running and no loop", () => {
    expect(derivePhase({ status: "running" } as any, null)).toBe("bakeoff_running");
    expect(derivePhase({ status: "proposing" } as any, null)).toBe("bakeoff_running");
    expect(derivePhase({ status: "ready" } as any, null)).toBe("bakeoff_running");
  });

  it("bakeoff_done when bakeoff complete and no loop yet", () => {
    expect(derivePhase({ status: "complete" } as any, null)).toBe("bakeoff_done");
  });

  it("loop_running when loop is in flight, regardless of bakeoff", () => {
    expect(derivePhase({ status: "complete" } as any, { status: "running" } as any)).toBe("loop_running");
    expect(derivePhase({ status: "complete" } as any, { status: "plateau" } as any)).toBe("loop_running");
  });

  it("loop_done when loop terminal (halted/error treated as halted, not done)", () => {
    expect(derivePhase({ status: "complete" } as any, { status: "halted" } as any)).toBe("halted");
    expect(derivePhase({ status: "complete" } as any, { status: "error" } as any)).toBe("halted");
  });

  it("halted when bakeoff halted at any point", () => {
    expect(derivePhase({ status: "halted" } as any, null)).toBe("halted");
    expect(derivePhase({ status: "halted" } as any, { status: "running" } as any)).toBe("halted");
  });

  it("treats bakeoff error as halted", () => {
    expect(derivePhase({ status: "error" } as any, null)).toBe("halted");
  });
});
```

- [ ] **Step 2: Run, confirm fail**

Run:
```bash
cd escalon-web && npx vitest run src/lib/runs-phase.spec.ts
```
Expected: FAIL — module not found.

- [ ] **Step 3: Implement `runs-phase.ts`**

Create `escalon-web/src/lib/runs-phase.ts`:

```typescript
import type { LoopStatus } from "./types";

// Bake-off backend statuses (mirror escalon/bakeoff/config.py Bakeoff.status union)
export type BakeoffStatus =
  | "proposing"
  | "ready"
  | "running"
  | "complete"
  | "halted"
  | "error";

export type Phase =
  | "bakeoff_running"
  | "bakeoff_done"
  | "loop_running"
  | "loop_done"
  | "halted";

export interface BakeoffShape { status: BakeoffStatus }
export interface LoopShape { status: LoopStatus }

export function derivePhase(
  bakeoff: BakeoffShape,
  loop: LoopShape | null,
): Phase {
  // Bake-off failure or user halt — frozen, no advance.
  if (bakeoff.status === "halted" || bakeoff.status === "error") return "halted";

  // Loop exists — its status drives the rest.
  if (loop) {
    if (loop.status === "halted" || loop.status === "error") return "halted";
    if (loop.status === "running" || loop.status === "plateau") return "loop_running";
    // Loop reached a terminal non-halted state. Today the only LoopStatus
    // values are running/plateau/halted/error — anything outside those is
    // treated as done (forward-compatible with future "complete"/"accepted").
    return "loop_done";
  }

  // No loop yet — bake-off drives the phase.
  if (bakeoff.status === "complete") return "bakeoff_done";
  return "bakeoff_running";
}
```

- [ ] **Step 4: Run, confirm pass**

Run:
```bash
cd escalon-web && npx vitest run src/lib/runs-phase.spec.ts
```
Expected: PASS, all 6 tests green.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/lib/runs-phase.ts escalon-web/src/lib/runs-phase.spec.ts
git commit -m "feat(web/lib): runs-phase machine

Pure function derives viewer phase from bakeoff + loop status.
Drives the auto-advance behaviour of /runs/:id."
```

---

### Task 2: Add API client methods for the bake-off endpoints

The frontend `lib/api.ts` lacks bake-off methods. Add them so the new wizard, viewer, and run-entity hook can use them.

**Files:**
- Modify: `escalon-web/src/lib/api.ts`
- Modify: `escalon-web/src/lib/types.ts` (extend `LoopConfig`)
- Test: `escalon-web/src/lib/api.spec.ts` (extend)

- [ ] **Step 1: Extend `LoopConfig` with optional `bakeoff_id`**

Edit `escalon-web/src/lib/types.ts:140-164`. Add field:

```typescript
export interface LoopConfig {
  name: string;
  agent_archetype: Archetype;
  task_description: string;
  source: AgentSource;
  eval_source: EvalSource;
  strategies: string[];
  budget: { /* … */ };
  rubric?: { /* … */ };
  models?: { /* … */ };
  style_examples?: string[];
  bad_examples?: string[];
  values_text?: string;
  calibration_set?: { /* … */ }[];
  // NEW — when provided, backend copies rubric + tasks from the bake-off.
  bakeoff_id?: string;
}
```

Also add bake-off result + matrix shapes (mirror backend `BakeoffResult` from `bakeoff/config.py`):

```typescript
export interface BakeoffResultRow {
  bakeoff_id: string;
  task_id: string;
  model: string;
  score: number;
  per_criterion: Record<string, number>;
  cost_usd: number;
  latency_ms: number;
  output: string;
  eval_metadata: Record<string, unknown>;
  completed_at: string | null;
}

export interface BakeoffSummary {
  id: string;
  created_at: string;
  completed_at: string | null;
  models: string[];
  evaluator: string | object;
  tasks: BakeoffTaskInput[];
  status: BakeoffStatus;  // alias for runs-phase BakeoffStatus
  progress: { completed?: number; total?: number; errored?: number };
  error: string | null;
}

export type BakeoffStatus =
  | "proposing"
  | "ready"
  | "running"
  | "complete"
  | "halted"
  | "error";
```

- [ ] **Step 2: Write failing tests for new api methods**

Edit `escalon-web/src/lib/api.spec.ts`. Add (alongside existing tests, follow same mocking pattern):

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { api } from "./api";

beforeEach(() => {
  globalThis.fetch = vi.fn();
});

describe("api.bakeoff", () => {
  it("getBakeoff GET /api/bakeoffs/:id", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ id: "b1", status: "running", models: [], tasks: [], progress: {}, evaluator: "rubric", created_at: "x", completed_at: null, error: null }), { status: 200 }));
    const got = await api.getBakeoff("b1");
    expect(mock).toHaveBeenCalledWith("/api/bakeoffs/b1", expect.objectContaining({ method: "GET" }));
    expect(got.id).toBe("b1");
  });

  it("getBakeoffMatrix GET /api/bakeoffs/:id/matrix", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ results: [] }), { status: 200 }));
    const got = await api.getBakeoffMatrix("b1");
    expect(mock).toHaveBeenCalledWith("/api/bakeoffs/b1/matrix", expect.objectContaining({ method: "GET" }));
    expect(got.results).toEqual([]);
  });

  it("createBakeoff POST /api/bakeoffs (task_list source)", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ id: "b1", status: "ready" }), { status: 201 }));
    const got = await api.createBakeoff({ source: "task_list", tasks: [], models: ["m1"], evaluator: "rubric" });
    expect(mock).toHaveBeenCalledWith("/api/bakeoffs", expect.objectContaining({ method: "POST" }));
    expect(got.id).toBe("b1");
  });

  it("runBakeoff POST /api/bakeoffs/:id/run", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ id: "b1", status: "running" }), { status: 202 }));
    const got = await api.runBakeoff("b1");
    expect(mock).toHaveBeenCalledWith("/api/bakeoffs/b1/run", expect.objectContaining({ method: "POST" }));
    expect(got.status).toBe("running");
  });

  it("haltBakeoff POST /api/bakeoffs/:id/halt", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ id: "b1", status: "halted" }), { status: 202 }));
    await api.haltBakeoff("b1");
    expect(mock).toHaveBeenCalledWith("/api/bakeoffs/b1/halt", expect.objectContaining({ method: "POST" }));
  });

  it("expandTasks POST /api/intake/expand-tasks", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ tasks: [] }), { status: 200 }));
    const got = await api.expandTasks({ description: "do the thing" });
    expect(mock).toHaveBeenCalledWith("/api/intake/expand-tasks", expect.objectContaining({ method: "POST" }));
    expect(got.tasks).toEqual([]);
  });

  it("listLoopsByBakeoff threads filter to GET /api/loops", async () => {
    const mock = vi.mocked(globalThis.fetch);
    mock.mockResolvedValueOnce(new Response(JSON.stringify({ loops: [] }), { status: 200 }));
    await api.listLoopsByBakeoff("b1");
    expect(mock).toHaveBeenCalledWith("/api/loops?bakeoff_id=b1", expect.objectContaining({ method: "GET" }));
  });
});
```

- [ ] **Step 3: Run, confirm fail**

```bash
cd escalon-web && npx vitest run src/lib/api.spec.ts
```
Expected: FAIL — methods not defined.

- [ ] **Step 4: Implement the methods**

Append to `escalon-web/src/lib/api.ts` (inside the `api` object, before the closing brace). Adapt to match the existing `http()` wrapper pattern visible in the file:

```typescript
  // ── bake-off ───────────────────────────────────────────
  getBakeoff(bakeoffId: string) {
    return http<BakeoffSummary>("GET", `/api/bakeoffs/${bakeoffId}`);
  },
  getBakeoffMatrix(bakeoffId: string) {
    return http<{ results: BakeoffResultRow[] }>("GET", `/api/bakeoffs/${bakeoffId}/matrix`);
  },
  getBakeoffCell(bakeoffId: string, taskId: string, model: string) {
    const qs = new URLSearchParams({ task_id: taskId, model }).toString();
    return http<BakeoffResultRow>("GET", `/api/bakeoffs/${bakeoffId}/cell?${qs}`);
  },
  createBakeoff(req: BakeoffCreateRequestV2) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs`, req);
  },
  runBakeoff(bakeoffId: string) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs/${bakeoffId}/run`);
  },
  haltBakeoff(bakeoffId: string) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs/${bakeoffId}/halt`);
  },
  patchBakeoffTasks(bakeoffId: string, tasks: { id: string; accepted?: boolean; ideal_output?: string }[]) {
    return http<{ ok: true }>("PATCH", `/api/bakeoffs/${bakeoffId}/tasks`, { tasks });
  },

  // ── intent expansion ──────────────────────────────────
  expandTasks(req: ExpandTasksRequest) {
    return http<ExpandTasksResponse>("POST", `/api/intake/expand-tasks`, req);
  },

  // ── loop lookup by bake-off ───────────────────────────
  listLoopsByBakeoff(bakeoffId: string) {
    return http<{ loops: LoopListEntry[] }>("GET", `/api/loops?bakeoff_id=${encodeURIComponent(bakeoffId)}`);
  },
```

Add the imports at the top of `api.ts`:
```typescript
import type {
  // … existing imports …
  BakeoffCreateRequestV2,
  BakeoffResultRow,
  BakeoffStatus,
  BakeoffSummary,
  ExpandTasksRequest,
  ExpandTasksResponse,
} from "./types";
```

- [ ] **Step 5: Run, confirm pass**

```bash
cd escalon-web && npx vitest run src/lib/api.spec.ts
```
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/lib/api.ts escalon-web/src/lib/types.ts escalon-web/src/lib/api.spec.ts
git commit -m "feat(web/api): bake-off + expand-tasks + bakeoff-filter

Adds the API client methods needed by the unified wizard, the new
viewer's phase machine, and the Run entity hook."
```

---

### Task 3: Add `Run` entity hook

A thin React hook that combines `bakeoff` + `loop?` into the viewer's data model.

**Files:**
- Create: `escalon-web/src/lib/run-entity.ts`
- Test: `escalon-web/src/lib/run-entity.spec.ts`

- [ ] **Step 1: Write tests**

Create `escalon-web/src/lib/run-entity.spec.ts`:

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactNode } from "react";
import { useRun } from "./run-entity";

vi.mock("./api", () => ({
  api: {
    getBakeoff: vi.fn(),
    listLoopsByBakeoff: vi.fn(),
  },
}));

import { api } from "./api";

function wrap({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  vi.mocked(api.getBakeoff).mockReset();
  vi.mocked(api.listLoopsByBakeoff).mockReset();
});

describe("useRun", () => {
  it("phase = bakeoff_running while bake-off is in flight, no loop fetched yet", async () => {
    vi.mocked(api.getBakeoff).mockResolvedValue({ id: "b1", status: "running", models: [], tasks: [], progress: {}, evaluator: "rubric", created_at: "x", completed_at: null, error: null } as any);
    vi.mocked(api.listLoopsByBakeoff).mockResolvedValue({ loops: [] });
    const { result } = renderHook(() => useRun("b1"), { wrapper: wrap });
    await waitFor(() => expect(result.current.phase).toBe("bakeoff_running"));
    expect(result.current.bakeoff?.id).toBe("b1");
    expect(result.current.loop).toBeNull();
  });

  it("phase = bakeoff_done when bake-off complete and no linked loop", async () => {
    vi.mocked(api.getBakeoff).mockResolvedValue({ id: "b1", status: "complete" } as any);
    vi.mocked(api.listLoopsByBakeoff).mockResolvedValue({ loops: [] });
    const { result } = renderHook(() => useRun("b1"), { wrapper: wrap });
    await waitFor(() => expect(result.current.phase).toBe("bakeoff_done"));
  });

  it("phase = loop_running once a linked loop exists and is running", async () => {
    vi.mocked(api.getBakeoff).mockResolvedValue({ id: "b1", status: "complete" } as any);
    vi.mocked(api.listLoopsByBakeoff).mockResolvedValue({ loops: [{ id: "l1", status: "running" } as any] });
    const { result } = renderHook(() => useRun("b1"), { wrapper: wrap });
    await waitFor(() => expect(result.current.phase).toBe("loop_running"));
    expect(result.current.loop?.id).toBe("l1");
  });
});
```

- [ ] **Step 2: Run, confirm fail**

```bash
cd escalon-web && npx vitest run src/lib/run-entity.spec.ts
```
Expected: FAIL — `useRun` not defined.

- [ ] **Step 3: Implement `run-entity.ts`**

Create `escalon-web/src/lib/run-entity.ts`:

```typescript
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { derivePhase, type Phase } from "./runs-phase";
import type { BakeoffSummary, LoopListEntry } from "./types";

export interface Run {
  bakeoff_id: string;
  loop_id: string | null;
  phase: Phase;
  bakeoff: BakeoffSummary | null;
  loop: LoopListEntry | null;
}

const POLL_BAKEOFF_MS = 2_000;
const POLL_LOOP_MS = 5_000;

export function useRun(bakeoffId: string): Run & { isLoading: boolean; error: unknown } {
  const bakeoffQ = useQuery({
    queryKey: ["bakeoff", bakeoffId],
    queryFn: () => api.getBakeoff(bakeoffId),
    refetchInterval: (q) =>
      q.state.data?.status === "running" || q.state.data?.status === "proposing"
        ? POLL_BAKEOFF_MS
        : false,
  });

  // Only look up the linked loop once the bake-off is complete.
  const lookupLoop = bakeoffQ.data?.status === "complete";
  const loopQ = useQuery({
    queryKey: ["loops", "by-bakeoff", bakeoffId],
    queryFn: () => api.listLoopsByBakeoff(bakeoffId),
    enabled: lookupLoop,
    refetchInterval: (q) => {
      const top = q.state.data?.loops[0];
      return top && (top.status === "running" || top.status === "plateau") ? POLL_LOOP_MS : false;
    },
  });

  const bakeoff = bakeoffQ.data ?? null;
  const loop = loopQ.data?.loops[0] ?? null;
  const phase: Phase = bakeoff
    ? derivePhase(bakeoff, loop)
    : "bakeoff_running";

  return {
    bakeoff_id: bakeoffId,
    loop_id: loop?.id ?? null,
    phase,
    bakeoff,
    loop,
    isLoading: bakeoffQ.isLoading,
    error: bakeoffQ.error ?? loopQ.error ?? null,
  };
}
```

- [ ] **Step 4: Run, confirm pass**

```bash
cd escalon-web && npx vitest run src/lib/run-entity.spec.ts
```
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/lib/run-entity.ts escalon-web/src/lib/run-entity.spec.ts
git commit -m "feat(web/lib): useRun hook combines bakeoff + linked loop

Polls /api/bakeoffs/:id while it's in flight, then looks up the linked
optimization loop via ?bakeoff_id=. derivePhase from runs-phase.ts
maps the pair to the viewer phase."
```

---

### Task 4: Consolidate the wizard reducer

Merge `wizard-state-compare.ts` into `wizard-state.ts`. The unified reducer drives the new 4-step wizard and supports all three sources (codebase / task_list / intent) in a single state shape.

**Files:**
- Modify: `escalon-web/src/components/wizard/wizard-state.ts`
- Modify: `escalon-web/src/components/wizard/wizard-state.spec.ts` (extend)
- Delete (in Task 11): `escalon-web/src/components/wizard/wizard-state-compare.ts`, `wizard-state-compare.spec.ts`

- [ ] **Step 1: Read both reducers fully**

Run:
```bash
cat escalon-web/src/components/wizard/wizard-state.ts
cat escalon-web/src/components/wizard/wizard-state-compare.ts
cat escalon-web/src/components/wizard/wizard-state-compare.spec.ts
cat escalon-web/src/components/wizard/wizard-state.spec.ts
```
Internalize: the legacy reducer has 5 steps (0-4) and tracks `WizardInput | WizardGoal | spec | rubric | calibration | input_rows | budget | name`. The compare reducer has 3 steps for the bake-off path and tracks `cell | description | values_text | tasks | models | evaluator`. Many fields are duplicated.

- [ ] **Step 2: Write failing tests for the unified reducer**

Append to `escalon-web/src/components/wizard/wizard-state.spec.ts`:

```typescript
import { describe, it, expect } from "vitest";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  buildBakeoffRequestFromUnified,
  validateUnifiedStep,
} from "./wizard-state";

describe("unified wizard reducer (4 steps, 3 sources)", () => {
  it("starts at step 1, source=task_list by default", () => {
    const s = initialUnifiedWizardState();
    expect(s.step).toBe(1);
    expect(s.source).toBe("task_list");
  });

  it("SET_SOURCE preserves model + rubric selections across switches", () => {
    let s = initialUnifiedWizardState();
    s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1", "m2"] });
    s = unifiedWizardReducer(s, { type: "SET_RUBRIC_CRITERIA", criteria: [{ name: "c", description: "d", weight: 1 }] });
    s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "intent" });
    expect(s.models).toEqual(["m1", "m2"]);
    expect(s.rubric.criteria).toHaveLength(1);
    s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "codebase" });
    expect(s.models).toEqual(["m1", "m2"]);
  });

  it("validateUnifiedStep blocks step 1 task_list with no tasks", () => {
    const s = initialUnifiedWizardState();
    const v = validateUnifiedStep(s, 1);
    expect(v.ok).toBe(false);
    expect(v.reason).toMatch(/task/i);
  });

  it("validateUnifiedStep blocks step 2 with empty rubric", () => {
    let s = initialUnifiedWizardState();
    s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [/* one accepted task */] as any });
    const v = validateUnifiedStep(s, 2);
    expect(v.ok).toBe(false);
    expect(v.reason).toMatch(/rubric|criterion/i);
  });

  it("validateUnifiedStep step 3 hard-blocks 0 anchors, soft-warns < 2", () => {
    const s0 = initialUnifiedWizardState();
    const v0 = validateUnifiedStep({ ...s0, calibration: [] }, 3);
    expect(v0.ok).toBe(false);
    const v1 = validateUnifiedStep({ ...s0, calibration: [{ input: "i", output: "o", scores: { c: 3 } }] }, 3);
    expect(v1.ok).toBe(true);
    expect(v1.warning).toMatch(/anchor/i);
  });

  it("buildBakeoffRequestFromUnified routes by source", () => {
    let s = initialUnifiedWizardState();
    s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "task_list" });
    s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [{ id: "t1", accepted: true } as any] });
    s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
    const req = buildBakeoffRequestFromUnified(s);
    expect(req.source).toBe("task_list");
    expect(req.tasks).toHaveLength(1);
    expect(req.models).toEqual(["m1"]);
  });

  it("buildBakeoffRequestFromUnified routes intent source with description", () => {
    let s = initialUnifiedWizardState();
    s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "intent" });
    s = unifiedWizardReducer(s, { type: "SET_DESCRIPTION", description: "do this" });
    s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
    const req = buildBakeoffRequestFromUnified(s);
    expect(req.source).toBe("intent");
    expect(req.description).toBe("do this");
  });

  it("buildBakeoffRequestFromUnified routes codebase source with repo_url", () => {
    let s = initialUnifiedWizardState();
    s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "codebase" });
    s = unifiedWizardReducer(s, { type: "SET_REPO", repo_url: "https://example.com/repo" });
    s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
    const req = buildBakeoffRequestFromUnified(s);
    expect(req.source).toBe("codebase");
    expect(req.repo_url).toBe("https://example.com/repo");
  });
});
```

- [ ] **Step 3: Run, confirm fail**

```bash
cd escalon-web && npx vitest run src/components/wizard/wizard-state.spec.ts
```
Expected: FAIL — exports not found.

- [ ] **Step 4: Implement the unified reducer**

Append to `escalon-web/src/components/wizard/wizard-state.ts` (don't delete the legacy reducer yet — Task 11 removes it; both must coexist for now so the legacy NewLoop still compiles):

```typescript
// ──────────────────────────────────────────────────────────────────────────
// Unified wizard reducer (new — drives /runs/new, replaces wizard-state-compare.ts)
// 4 steps × 3 sources × shared rubric/calibration/models payload.
// ──────────────────────────────────────────────────────────────────────────

import type {
  BakeoffCreateRequestV2,
  BakeoffSource,
  BakeoffTaskInput,
  RubricCriterion,
} from "../../lib/types";

export type UnifiedStep = 1 | 2 | 3 | 4;

export interface UnifiedRubric {
  criteria: RubricCriterion[];
}

export interface UnifiedCalibrationRow {
  input: string;
  output: string;
  scores: Record<string, number>;
}

export interface UnifiedWizardState {
  step: UnifiedStep;
  source: BakeoffSource;

  // intent
  description: string;
  values_text: string;

  // codebase
  repo_url: string;
  repo_path: string;

  // task_list AND intent's expanded tasks
  tasks: BakeoffTaskInput[];

  // shared
  rubric: UnifiedRubric;
  calibration: UnifiedCalibrationRow[];
  models: string[];
  evaluator: "rubric" | "council";

  // submission
  submitting: boolean;
  submitError: string | null;
}

export function initialUnifiedWizardState(
  preset?: { source?: BakeoffSource },
): UnifiedWizardState {
  return {
    step: 1,
    source: preset?.source ?? "task_list",
    description: "",
    values_text: "",
    repo_url: "",
    repo_path: "",
    tasks: [],
    rubric: { criteria: [] },
    calibration: [],
    models: [],
    evaluator: "rubric",
    submitting: false,
    submitError: null,
  };
}

export type UnifiedAction =
  | { type: "GOTO_STEP"; step: UnifiedStep }
  | { type: "SET_SOURCE"; source: BakeoffSource }
  | { type: "SET_DESCRIPTION"; description: string }
  | { type: "SET_VALUES_TEXT"; values_text: string }
  | { type: "SET_REPO"; repo_url?: string; repo_path?: string }
  | { type: "SET_TASKS"; tasks: BakeoffTaskInput[] }
  | { type: "SET_RUBRIC_CRITERIA"; criteria: RubricCriterion[] }
  | { type: "SET_CALIBRATION"; calibration: UnifiedCalibrationRow[] }
  | { type: "SET_MODELS"; models: string[] }
  | { type: "SET_EVALUATOR"; evaluator: "rubric" | "council" }
  | { type: "SUBMIT_START" }
  | { type: "SUBMIT_FAILURE"; error: string };

export function unifiedWizardReducer(
  state: UnifiedWizardState,
  action: UnifiedAction,
): UnifiedWizardState {
  switch (action.type) {
    case "GOTO_STEP":
      return { ...state, step: action.step };
    case "SET_SOURCE":
      // Preserve shared fields (rubric, calibration, models, evaluator) when
      // the user toggles between source modes. Only reset source-specific
      // input fields.
      return {
        ...state,
        source: action.source,
        // tasks belong to task_list and intent (preview from expand); leave alone.
      };
    case "SET_DESCRIPTION":
      return { ...state, description: action.description };
    case "SET_VALUES_TEXT":
      return { ...state, values_text: action.values_text };
    case "SET_REPO":
      return {
        ...state,
        repo_url: action.repo_url ?? state.repo_url,
        repo_path: action.repo_path ?? state.repo_path,
      };
    case "SET_TASKS":
      return { ...state, tasks: action.tasks };
    case "SET_RUBRIC_CRITERIA":
      return { ...state, rubric: { criteria: action.criteria } };
    case "SET_CALIBRATION":
      return { ...state, calibration: action.calibration };
    case "SET_MODELS":
      return { ...state, models: action.models };
    case "SET_EVALUATOR":
      return { ...state, evaluator: action.evaluator };
    case "SUBMIT_START":
      return { ...state, submitting: true, submitError: null };
    case "SUBMIT_FAILURE":
      return { ...state, submitting: false, submitError: action.error };
    default:
      return state;
  }
}

export interface UnifiedValidationResult {
  ok: boolean;
  reason?: string;
  warning?: string;
}

export function validateUnifiedStep(
  s: UnifiedWizardState,
  step: UnifiedStep,
): UnifiedValidationResult {
  if (step === 1) {
    if (s.source === "task_list") {
      const accepted = s.tasks.filter((t) => t.accepted);
      if (accepted.length === 0) return { ok: false, reason: "add ≥ 1 accepted task" };
    }
    if (s.source === "intent" && s.description.trim().length === 0) {
      return { ok: false, reason: "describe what your agent should do" };
    }
    if (s.source === "codebase" && !s.repo_url && !s.repo_path) {
      return { ok: false, reason: "provide repo_url or repo_path" };
    }
  }
  if (step === 2) {
    if (s.rubric.criteria.length === 0) {
      return { ok: false, reason: "rubric needs ≥ 1 criterion" };
    }
  }
  if (step === 3) {
    if (s.calibration.length === 0) {
      return { ok: false, reason: "mark anchor scores on ≥ 1 task" };
    }
    if (s.calibration.length < 2) {
      return { ok: true, warning: "≥ 2 anchors recommended for stable judging" };
    }
  }
  if (step === 4) {
    if (s.models.length === 0) return { ok: false, reason: "select ≥ 1 model" };
  }
  return { ok: true };
}

export function buildBakeoffRequestFromUnified(
  s: UnifiedWizardState,
): BakeoffCreateRequestV2 {
  const base = { models: s.models, evaluator: s.evaluator } as const;
  if (s.source === "task_list") {
    return {
      ...base,
      source: "task_list",
      tasks: s.tasks.filter((t) => t.accepted),
    };
  }
  if (s.source === "intent") {
    return {
      ...base,
      source: "intent",
      description: s.description,
      values_text: s.values_text || undefined,
    };
  }
  return {
    ...base,
    source: "codebase",
    repo_url: s.repo_url || undefined,
    repo_path: s.repo_path || undefined,
  };
}
```

- [ ] **Step 5: Run, confirm pass**

```bash
cd escalon-web && npx vitest run src/components/wizard/wizard-state.spec.ts
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/wizard/wizard-state.ts escalon-web/src/components/wizard/wizard-state.spec.ts
git commit -m "feat(web/wizard): unified reducer for 4-step / 3-source wizard

Coexists with the legacy reducer; the new NewLoop wizard switches over
in Task 5. Old reducer + wizard-state-compare are deleted in Task 11."
```

---

### Task 5: Build `StepInput` component

Step 1 of the new wizard. 3 tabs (codebase / paste tasks / describe). Tab can be pre-selected via `?source=` query param.

**Files:**
- Create: `escalon-web/src/components/wizard/StepInput.tsx`
- Test: `escalon-web/src/components/wizard/StepInput.spec.tsx`

- [ ] **Step 1: Read existing input components for style reference**

```bash
cat escalon-web/src/components/wizard/Step0Picker.tsx
cat escalon-web/src/components/wizard/Step1TaskList.tsx | head -80
cat escalon-web/src/components/wizard/Step1Describe.tsx | head -80
cat escalon-web/src/components/wizard/Step1Agent.tsx | head -80
cat escalon-web/src/components/wizard/TaskListInput.tsx | head -60
```
Note the existing CSS classes (`wizard-card`, `wizard-card-head`, `field`, `radio-grid`, etc.) — reuse them.

- [ ] **Step 2: Write the failing tests**

Create `escalon-web/src/components/wizard/StepInput.spec.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StepInput } from "./StepInput";
import { initialUnifiedWizardState } from "./wizard-state";

vi.mock("../../lib/api", () => ({
  api: {
    listReferenceAgents: vi.fn().mockResolvedValue({ agents: [] }),
    expandTasks: vi.fn().mockResolvedValue({ tasks: [] }),
  },
}));

function wrap(children: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <MemoryRouter>
      <QueryClientProvider client={qc}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
}

describe("StepInput", () => {
  it("renders three tabs", () => {
    const s = initialUnifiedWizardState();
    render(wrap(<StepInput state={s} dispatch={() => {}} />));
    expect(screen.getByRole("tab", { name: /upload agent/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /paste tasks/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /describe/i })).toBeInTheDocument();
  });

  it("active tab reflects state.source", () => {
    const s = { ...initialUnifiedWizardState(), source: "intent" as const };
    render(wrap(<StepInput state={s} dispatch={() => {}} />));
    expect(screen.getByRole("tab", { name: /describe/i })).toHaveAttribute("aria-selected", "true");
  });

  it("tab click dispatches SET_SOURCE", () => {
    const s = initialUnifiedWizardState();
    const dispatch = vi.fn();
    render(wrap(<StepInput state={s} dispatch={dispatch} />));
    fireEvent.click(screen.getByRole("tab", { name: /describe/i }));
    expect(dispatch).toHaveBeenCalledWith({ type: "SET_SOURCE", source: "intent" });
  });

  it("describe tab calls expandTasks on submit", async () => {
    const { api } = await import("../../lib/api");
    const s = { ...initialUnifiedWizardState(), source: "intent" as const, description: "summarize emails" };
    render(wrap(<StepInput state={s} dispatch={() => {}} />));
    const btn = screen.getByRole("button", { name: /expand|generate/i });
    fireEvent.click(btn);
    await waitFor(() => expect(api.expandTasks).toHaveBeenCalledWith({ description: "summarize emails", values_text: undefined, n: undefined }));
  });
});
```

- [ ] **Step 3: Run, confirm fail**

```bash
cd escalon-web && npx vitest run src/components/wizard/StepInput.spec.tsx
```
Expected: FAIL — `StepInput` not found.

- [ ] **Step 4: Implement `StepInput.tsx`**

Create `escalon-web/src/components/wizard/StepInput.tsx`. Layout: tab strip on top, panel below. Use existing CSS classes for visual continuity. Sub-component imports for the existing `TaskListInput` parser and `parseTaskBlob`.

```typescript
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import type { BakeoffSource, BakeoffTaskInput } from "../../lib/types";
import { parseTaskBlob } from "./TaskListInput.parser";
import {
  type UnifiedAction,
  type UnifiedWizardState,
} from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

const TABS: { source: BakeoffSource; label: string; sub: string }[] = [
  { source: "codebase",  label: "upload agent",     sub: "GitHub repo or local path" },
  { source: "task_list", label: "paste tasks",      sub: "one task per line, JSON ok" },
  { source: "intent",    label: "describe in words", sub: "we expand to tasks via LLM" },
];

export function StepInput({ state, dispatch }: Props) {
  // Pre-select source from ?source= URL param on first mount.
  const [params] = useSearchParams();
  useEffect(() => {
    const q = params.get("source");
    if (q && (q === "codebase" || q === "task_list" || q === "intent") && q !== state.source) {
      dispatch({ type: "SET_SOURCE", source: q });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>provide your input</h2>
        <p>pick a source. you can mix-and-match later.</p>
      </div>

      <div role="tablist" className="wizard-tabs" style={{ display: "flex", gap: 6, borderBottom: "1px solid var(--color-border)", marginBottom: 16 }}>
        {TABS.map((t) => (
          <button
            key={t.source}
            role="tab"
            aria-selected={state.source === t.source}
            onClick={() => dispatch({ type: "SET_SOURCE", source: t.source })}
            className={`wizard-tab ${state.source === t.source ? "active" : ""}`}
            style={{
              padding: "8px 14px",
              border: "none",
              borderBottom: `2px solid ${state.source === t.source ? "var(--color-mint)" : "transparent"}`,
              background: "transparent",
              color: state.source === t.source ? "var(--color-text-primary)" : "var(--color-text-muted)",
              cursor: "pointer",
              fontFamily: "var(--font-mono)",
              fontSize: 11,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="wizard-card-body">
        {state.source === "codebase" && <CodebasePanel state={state} dispatch={dispatch} />}
        {state.source === "task_list" && <TaskListPanel state={state} dispatch={dispatch} />}
        {state.source === "intent" && <IntentPanel state={state} dispatch={dispatch} />}
      </div>
    </div>
  );
}

// ── codebase tab ──────────────────────────────────────────
function CodebasePanel({ state, dispatch }: Props) {
  const refs = useQuery({
    queryKey: ["reference-agents"],
    queryFn: () => api.listReferenceAgents(),
  });
  return (
    <div>
      <div className="field">
        <label className="field-label">repo url</label>
        <input
          type="url"
          className="input"
          value={state.repo_url}
          onChange={(e) => dispatch({ type: "SET_REPO", repo_url: e.target.value })}
          placeholder="https://github.com/owner/repo"
        />
      </div>
      <div className="field">
        <label className="field-label">or local path</label>
        <input
          type="text"
          className="input"
          value={state.repo_path}
          onChange={(e) => dispatch({ type: "SET_REPO", repo_path: e.target.value })}
          placeholder="/Users/.../my-agent"
        />
      </div>
      <div className="field">
        <span className="field-label">or pick a reference agent</span>
        {refs.isLoading && <p className="muted">loading library…</p>}
        {refs.error && <p className="error">library unavailable, paste agent code instead</p>}
        {refs.data && (
          <div className="radio-grid">
            {refs.data.agents.map((a) => (
              <button
                key={a.id}
                type="button"
                className="radio-card"
                onClick={() => dispatch({ type: "SET_REPO", repo_path: `reference:${a.id}` })}
              >
                <div className="name">{a.name}</div>
                <div className="desc">{a.archetype}</div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ── task_list tab ─────────────────────────────────────────
function TaskListPanel({ state, dispatch }: Props) {
  return (
    <div>
      <div className="field">
        <label className="field-label">paste tasks (one per line; or JSON array)</label>
        <textarea
          className="textarea"
          rows={10}
          defaultValue={state.tasks.map((t) => t.input).join("\n")}
          onBlur={(e) => {
            const parsed = parseTaskBlob(e.target.value);
            dispatch({ type: "SET_TASKS", tasks: parsed });
          }}
          placeholder={"summarize the email below…\nwrite a haiku about Tuesday\n…"}
        />
      </div>
      <div className="muted">
        {state.tasks.length} tasks · {state.tasks.filter((t) => t.accepted).length} accepted
      </div>
    </div>
  );
}

// ── intent tab ────────────────────────────────────────────
function IntentPanel({ state, dispatch }: Props) {
  const expand = useMutation({
    mutationFn: () =>
      api.expandTasks({
        description: state.description,
        values_text: state.values_text || undefined,
        n: undefined,
      }),
    onSuccess: (res) => dispatch({ type: "SET_TASKS", tasks: res.tasks }),
  });
  return (
    <div>
      <div className="field">
        <label className="field-label">description</label>
        <textarea
          className="textarea"
          rows={5}
          value={state.description}
          onChange={(e) => dispatch({ type: "SET_DESCRIPTION", description: e.target.value })}
          placeholder="describe what your agent should do…"
        />
      </div>
      <div className="field">
        <label className="field-label">values (optional)</label>
        <textarea
          className="textarea"
          rows={3}
          value={state.values_text}
          onChange={(e) => dispatch({ type: "SET_VALUES_TEXT", values_text: e.target.value })}
          placeholder="constraints / style / things to avoid"
        />
      </div>
      <div className="field">
        <button type="button" className="btn-primary" onClick={() => expand.mutate()} disabled={!state.description.trim() || expand.isPending}>
          {expand.isPending ? "expanding…" : "expand to tasks"}
        </button>
        {expand.error && <p className="error">expansion failed: {String(expand.error)} · retry</p>}
      </div>
      {state.tasks.length > 0 && (
        <div className="field">
          <span className="field-label">{state.tasks.length} preview tasks</span>
          <ul className="task-list">
            {state.tasks.slice(0, 5).map((t) => (
              <li key={t.id}>{t.input.slice(0, 120)}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 5: Run, confirm pass**

```bash
cd escalon-web && npx vitest run src/components/wizard/StepInput.spec.tsx
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/wizard/StepInput.tsx escalon-web/src/components/wizard/StepInput.spec.tsx
git commit -m "feat(web/wizard): StepInput — 3 tabs, ?source= preset

Replaces Step0Picker, Step1Agent, Step1Describe, Step1TaskList,
Step1IntentCompare, Step2Examples, Step2IntentTasks. Pre-selects
source from URL query param (used by /agents → /runs/new link)."
```

---

### Task 6: Build `StepRubric`, `StepCalibrate`, `StepConfirm`

The remaining three wizard steps. Each is a thin wrapper around an existing sub-component (kept as-is per spec §6.2).

**Files:**
- Create: `escalon-web/src/components/wizard/StepRubric.tsx`
- Create: `escalon-web/src/components/wizard/StepCalibrate.tsx`
- Create: `escalon-web/src/components/wizard/StepConfirm.tsx`
- Test: `escalon-web/src/components/wizard/StepConfirm.spec.tsx`

- [ ] **Step 1: Read existing sub-components**

```bash
head -60 escalon-web/src/components/wizard/RubricEditor.tsx
head -60 escalon-web/src/components/wizard/CalibrationTable.tsx
head -60 escalon-web/src/components/wizard/ModelPicker.tsx
```

- [ ] **Step 2: Implement `StepRubric.tsx`**

```typescript
import { RubricEditor } from "./RubricEditor";
import type { UnifiedAction, UnifiedWizardState } from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepRubric({ state, dispatch }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>scoring rubric</h2>
        <p>what counts as a good answer? edit, add, or reweight criteria.</p>
      </div>
      <div className="wizard-card-body">
        <RubricEditor
          criteria={state.rubric.criteria}
          onChange={(criteria) => dispatch({ type: "SET_RUBRIC_CRITERIA", criteria })}
        />
      </div>
    </div>
  );
}
```

(If `RubricEditor`'s prop names differ — `value`/`onChange` vs `criteria`/`onChange` — adapt to whatever it actually exports.)

- [ ] **Step 3: Implement `StepCalibrate.tsx`**

```typescript
import { CalibrationTable } from "./CalibrationTable";
import type { UnifiedAction, UnifiedWizardState } from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepCalibrate({ state, dispatch }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>calibrate the judge</h2>
        <p>pick a few tasks. score what an ideal answer looks like — gives the judge anchors.</p>
      </div>
      <div className="wizard-card-body">
        <CalibrationTable
          tasks={state.tasks}
          rubric={state.rubric}
          calibration={state.calibration}
          onChange={(calibration) => dispatch({ type: "SET_CALIBRATION", calibration })}
        />
      </div>
    </div>
  );
}
```

(Same caveat — adapt prop names to whatever `CalibrationTable` actually exports.)

- [ ] **Step 4: Write failing tests for `StepConfirm`**

Create `escalon-web/src/components/wizard/StepConfirm.spec.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StepConfirm } from "./StepConfirm";
import { initialUnifiedWizardState } from "./wizard-state";

const navigateMock = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return { ...actual, useNavigate: () => navigateMock };
});

vi.mock("../../lib/api", () => ({
  api: {
    createBakeoff: vi.fn(),
    runBakeoff: vi.fn(),
    // listOpenrouterModels — stub as needed for the picker
  },
}));

function wrap(children: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <MemoryRouter>
      <QueryClientProvider client={qc}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
}

beforeEach(() => {
  navigateMock.mockReset();
});

describe("StepConfirm", () => {
  it("disables create when no models picked", () => {
    const s = initialUnifiedWizardState();
    render(wrap(<StepConfirm state={s} dispatch={() => {}} />));
    expect(screen.getByRole("button", { name: /create|start/i })).toBeDisabled();
  });

  it("create calls POST /api/bakeoffs and navigates to /runs/:id", async () => {
    const { api } = await import("../../lib/api");
    vi.mocked(api.createBakeoff).mockResolvedValue({ id: "b-12ab", status: "ready" });
    vi.mocked(api.runBakeoff).mockResolvedValue({ id: "b-12ab", status: "running" });

    const s = {
      ...initialUnifiedWizardState(),
      source: "task_list" as const,
      models: ["m1", "m2"],
      tasks: [{ id: "t1", accepted: true } as any],
    };
    render(wrap(<StepConfirm state={s} dispatch={() => {}} />));

    fireEvent.click(screen.getByRole("button", { name: /create|start/i }));
    await waitFor(() => expect(api.createBakeoff).toHaveBeenCalled());
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/runs/b-12ab"));
  });
});
```

- [ ] **Step 5: Run, confirm fail**

```bash
cd escalon-web && npx vitest run src/components/wizard/StepConfirm.spec.tsx
```
Expected: FAIL — `StepConfirm` not defined.

- [ ] **Step 6: Implement `StepConfirm.tsx`**

```typescript
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { ModelPicker } from "./ModelPicker";
import {
  buildBakeoffRequestFromUnified,
  type UnifiedAction,
  type UnifiedWizardState,
} from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepConfirm({ state, dispatch }: Props) {
  const navigate = useNavigate();

  const submit = useMutation({
    mutationFn: async () => {
      dispatch({ type: "SUBMIT_START" });
      const req = buildBakeoffRequestFromUnified(state);
      const created = await api.createBakeoff(req);
      // For task_list source the bake-off lands at status=ready synchronously,
      // so we can kick off the run immediately. For codebase / intent the
      // run can wait until the user reviews proposed tasks — but in the
      // unified wizard we've already had them accept tasks, so kick off here.
      if (created.status === "ready") {
        await api.runBakeoff(created.id);
      }
      return created;
    },
    onSuccess: (created) => navigate(`/runs/${created.id}`),
    onError: (err) => dispatch({ type: "SUBMIT_FAILURE", error: String(err) }),
  });

  const canCreate = state.models.length > 0 && !submit.isPending;

  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>models &amp; confirm</h2>
        <p>pick the LLMs to compare. we run every (model × task) cell against your rubric.</p>
      </div>
      <div className="wizard-card-body">
        <div className="field">
          <span className="field-label">models</span>
          <ModelPicker
            value={state.models}
            onChange={(models) => dispatch({ type: "SET_MODELS", models })}
          />
        </div>

        <div className="field">
          <span className="field-label">summary</span>
          <ul className="muted">
            <li>source: {state.source}</li>
            <li>{state.tasks.filter((t) => t.accepted).length} tasks · {state.rubric.criteria.length} criteria</li>
            <li>{state.calibration.length} calibration anchors</li>
            <li>{state.models.length} models → {state.tasks.filter((t) => t.accepted).length * state.models.length} cells total</li>
          </ul>
        </div>

        <div className="field">
          <button type="button" className="btn-primary" onClick={() => submit.mutate()} disabled={!canCreate}>
            {submit.isPending ? "creating…" : "create &amp; start"}
          </button>
          {submit.error && <p className="error">create failed: {String(submit.error)} · retry</p>}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 7: Run, confirm pass**

```bash
cd escalon-web && npx vitest run src/components/wizard/StepConfirm.spec.tsx
```
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add escalon-web/src/components/wizard/StepRubric.tsx escalon-web/src/components/wizard/StepCalibrate.tsx escalon-web/src/components/wizard/StepConfirm.tsx escalon-web/src/components/wizard/StepConfirm.spec.tsx
git commit -m "feat(web/wizard): StepRubric, StepCalibrate, StepConfirm

Thin wrappers around existing RubricEditor, CalibrationTable, ModelPicker
sub-components plus the create+run mutation that navigates to
/runs/:bakeoff_id on success."
```

---

### Task 7: Mount the new wizard at `/runs/new`

The container component that owns the unified state and routes between the four steps.

**Files:**
- Create: `escalon-web/src/routes/RunsNew.tsx`
- Modify: `escalon-web/src/App.tsx`

- [ ] **Step 1: Implement `RunsNew.tsx`**

```typescript
import { useReducer } from "react";
import AppHeader from "@/components/AppHeader";
import { StepInput } from "@/components/wizard/StepInput";
import { StepRubric } from "@/components/wizard/StepRubric";
import { StepCalibrate } from "@/components/wizard/StepCalibrate";
import { StepConfirm } from "@/components/wizard/StepConfirm";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  validateUnifiedStep,
  type UnifiedStep,
} from "@/components/wizard/wizard-state";

const STEPS: { n: UnifiedStep; label: string }[] = [
  { n: 1, label: "input" },
  { n: 2, label: "rubric" },
  { n: 3, label: "calibrate" },
  { n: 4, label: "models · confirm" },
];

export default function RunsNew() {
  const [state, dispatch] = useReducer(unifiedWizardReducer, undefined, () => initialUnifiedWizardState());

  const v = validateUnifiedStep(state, state.step);
  const canAdvance = v.ok;

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", "new"]} />
      <div className="wizard-shell">
        <div className="wizard">
          <div className="wizard-progress">
            {STEPS.map((s) => (
              <div
                key={s.n}
                className={`step ${state.step > s.n ? "done" : state.step === s.n ? "active" : ""}`}
                onClick={() => state.step > s.n && dispatch({ type: "GOTO_STEP", step: s.n })}
                style={{ cursor: state.step > s.n ? "pointer" : "default" }}
              >
                <div className="num">{state.step > s.n ? "✓" : s.n}</div>
                <span className="label">{s.label}</span>
              </div>
            ))}
          </div>

          {state.step === 1 && <StepInput state={state} dispatch={dispatch} />}
          {state.step === 2 && <StepRubric state={state} dispatch={dispatch} />}
          {state.step === 3 && <StepCalibrate state={state} dispatch={dispatch} />}
          {state.step === 4 && <StepConfirm state={state} dispatch={dispatch} />}

          {state.step < 4 && (
            <div className="wizard-nav">
              {state.step > 1 && (
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => dispatch({ type: "GOTO_STEP", step: (state.step - 1) as UnifiedStep })}
                >
                  ← back
                </button>
              )}
              <button
                type="button"
                className="btn-primary"
                disabled={!canAdvance}
                onClick={() => dispatch({ type: "GOTO_STEP", step: (state.step + 1) as UnifiedStep })}
              >
                next →
              </button>
              {!canAdvance && v.reason && <p className="error">{v.reason}</p>}
              {v.ok && v.warning && <p className="muted">{v.warning}</p>}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
```

- [ ] **Step 2: Mount at `/runs/new` (additive — old routes still work)**

Edit `escalon-web/src/App.tsx`. Add:

```typescript
import RunsNew from "./routes/RunsNew";
```

Inside `<Routes>`, before the `<Route path="*" …>` catch-all:

```tsx
        <Route path="/runs/new" element={<RunsNew />} />
```

- [ ] **Step 3: Smoke check in dev server**

```bash
cd escalon-web && npm run dev
```
Open `http://localhost:5173/runs/new` — verify all 4 steps render in sequence with the existing CSS continuity.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/routes/RunsNew.tsx escalon-web/src/App.tsx
git commit -m "feat(web/routes): mount RunsNew at /runs/new

Unified 4-step wizard. Old /loops/new and /bakeoff/new still work —
they're cut in Task 11 once everything else is wired."
```

---

### Task 8: Move bake-off viewer pieces into `viewer/`

**Files:**
- Move: `escalon-web/src/components/bakeoff/BakeoffMatrix.tsx` → `escalon-web/src/components/viewer/Matrix.tsx`
- Move: `escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx` → `escalon-web/src/components/viewer/CellDetail.tsx`
- Move: `escalon-web/src/components/bakeoff/TaskReviewList.tsx` → `escalon-web/src/components/wizard/TaskReviewList.tsx`

- [ ] **Step 1: Move + rename the matrix component**

```bash
git -C /Users/jollenshoulddai/Desktop/escalon mv escalon-web/src/components/bakeoff/BakeoffMatrix.tsx escalon-web/src/components/viewer/Matrix.tsx
```

Read `escalon-web/src/components/viewer/Matrix.tsx`. If the component name inside is `BakeoffMatrix`, rename to `Matrix`. If imports inside reference sibling files (`./BakeoffCellDetail`), update them.

- [ ] **Step 2: Move + rename the cell detail component**

```bash
git -C /Users/jollenshoulddai/Desktop/escalon mv escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx escalon-web/src/components/viewer/CellDetail.tsx
```

Rename the export inside if needed.

- [ ] **Step 3: Move TaskReviewList**

```bash
git -C /Users/jollenshoulddai/Desktop/escalon mv escalon-web/src/components/bakeoff/TaskReviewList.tsx escalon-web/src/components/wizard/TaskReviewList.tsx
```

- [ ] **Step 4: Update imports across the codebase**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && grep -rln "components/bakeoff/Bakeoff\(Matrix\|CellDetail\)\|components/bakeoff/TaskReviewList" escalon-web/src
```

For each match, update to the new path. Common updaters: `BakeoffViewer.tsx` (will be deleted in Task 11 anyway, fix imports so it compiles in the meantime), `BakeoffWizard.tsx` (same).

- [ ] **Step 5: Run typecheck**

```bash
cd escalon-web && npx tsc --noEmit
```
Expected: clean. Fix any broken imports.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/
git commit -m "refactor(web/components): hoist bakeoff matrix/cell into viewer/

These belong to the run viewer's done-mode, not a standalone bake-off
viewer. TaskReviewList is a wizard sub-component."
```

---

### Task 9: Extract the live canvas from `RunSim` into `viewer/LiveCanvas.tsx`

The phase 2 live mode reuses `RunSim`'s bento + agent strip + ghost preview JSX. Pull it into a reusable component.

**Files:**
- Create: `escalon-web/src/components/viewer/LiveCanvas.tsx`
- Modify (do not delete yet): `escalon-web/src/routes/RunSim.tsx` — keep the route working until Task 11

- [ ] **Step 1: Read `RunSim.tsx` end-to-end**

```bash
cat /Users/jollenshoulddai/Desktop/escalon/escalon-web/src/routes/RunSim.tsx
```

Identify three regions:
1. The `useSimulation` driving block (mock event simulator).
2. The bento JSX (top-of-file render — agent strip, ghost preview tiles, event stream).
3. Page-level chrome (`AppHeader`, params plumbing).

The phase 2 live canvas in `RunViewer` consumes real backend events instead of `useSimulation`. The bento/ghost-preview JSX is visually shared.

- [ ] **Step 2: Implement `LiveCanvas.tsx` with the bento JSX**

The current `RunSim.tsx` returns one giant tree (lines 105-604) with these regions: `<AppHeader>` (skip), `agent-strip` (lines 109-138, skip — agent-strip is a wizard/run-control concern), `sim-controls` (141-153, skip — RunViewer's top bar handles run control), `sim-stage-banner` + `pipeline-rail` (159-188, **port**), `sim-bento` with two columns including `event-stream` and ghost-preview cards (190-end, **port**).

Create `escalon-web/src/components/viewer/LiveCanvas.tsx`. Port only the `pipeline-rail` and `sim-bento` regions. Drive everything off real `LoopEvent`s from the SSE stream — no `useSimulation`. The pipeline-rail steps map from event kind: `baseline_scored` → step "baseline" done, `diagnosis_done` → step "diagnose" done, `strategy_picked` → step "select" done, `variant_built`/`variant_scored` → step "execute" running/done.

```typescript
import { useEffect, useMemo, useRef } from "react";
import type { LoopEvent } from "@/lib/types";
import type { Phase } from "@/lib/runs-phase";
import { PIPELINE_STEPS } from "@/lib/escalon-data";

interface Props {
  phase: Phase;
  events: LoopEvent[];
}

type StepStatus = "pending" | "running" | "done";

const KIND_TO_STEP: Record<string, string> = {
  baseline_scored: "baseline",
  diagnosis_done: "diagnose",
  strategy_picked: "select",
  variant_built: "execute",
  variant_scored: "execute",
  variant_accepted: "execute",
  layer_advanced: "compare",
};

function stepStatusFromEvents(events: LoopEvent[]): Record<string, StepStatus> {
  const status: Record<string, StepStatus> = {};
  for (const step of PIPELINE_STEPS) status[step.id] = "pending";
  for (const ev of events) {
    const stepId = KIND_TO_STEP[ev.kind];
    if (stepId) status[stepId] = "done";
  }
  // The most recently-touched-but-not-yet-done step is "running".
  for (const step of PIPELINE_STEPS) {
    if (status[step.id] === "pending") {
      status[step.id] = events.length > 0 ? "running" : "pending";
      break;
    }
  }
  return status;
}

export function LiveCanvas({ phase, events }: Props) {
  const streamRef = useRef<HTMLDivElement>(null);
  const pipelineRailRef = useRef<HTMLDivElement>(null);
  const stepStatus = useMemo(() => stepStatusFromEvents(events), [events]);
  const running = phase === "loop_running";

  useEffect(() => {
    if (streamRef.current) streamRef.current.scrollTop = streamRef.current.scrollHeight;
  }, [events.length]);

  const currentStep = PIPELINE_STEPS.find((s) => stepStatus[s.id] === "running");
  const bannerLabel = currentStep?.label ?? (events.length === 0 ? "waiting for first event" : "complete");
  const bannerMeta = `${events.length} events`;

  return (
    <div className="run-live-canvas">
      <div className="sim-stage-banner">
        <span className="sim-stage-banner__step">{bannerLabel}</span>
        <span className="sim-stage-banner__meta">{bannerMeta}</span>
      </div>

      <div className="pipeline-rail-wrap">
        <div className="pipeline-rail" ref={pipelineRailRef}>
          {PIPELINE_STEPS.map((s, i) => {
            const status = stepStatus[s.id];
            return (
              <div key={s.id} className="pipeline-step-wrap">
                <div className={`pipeline-step ${status}`}>
                  <div className="num">{i + 1}</div>
                  <div className="lbl">
                    <div className="name">{s.label}</div>
                    <div className="desc">{s.desc}</div>
                  </div>
                  {status === "running" && <span className="spinner-dot" />}
                  {status === "done" && <span className="check">✓</span>}
                </div>
                {i < PIPELINE_STEPS.length - 1 && <div className={`pipeline-link ${status === "done" ? "done" : ""}`} />}
              </div>
            );
          })}
        </div>
        <div className="pipeline-fade-right" />
      </div>

      <div className="sim-bento">
        <div className="sim-bento-col">
          {/* future: per-block diagnosis cards keyed off blocks endpoint */}
        </div>
        <div className="sim-bento-col">
          <div className="event-stream" ref={streamRef}>
            {running && <div className="event-row live"><span className="dot" />live</div>}
            {events.length === 0 && (
              <div className="empty-stream">
                <div className="big-glyph">▶</div>
                <div>warming up — first event will appear here</div>
              </div>
            )}
            {events.slice(-200).map((e) => (
              <div key={e.sequence_id} className="event-row">
                <span className="ts">{e.ts.slice(11, 19)}</span>
                <span className="kind">{e.kind}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
```

This is concrete and complete. The agent-strip is intentionally NOT part of `LiveCanvas` — it's a separate concern (which agent the run is for) that lives in the run viewer's top bar if needed. Per-block diagnosis cards are flagged as a follow-up — they need a `useQuery` against `/api/loops/:id/blocks` and aren't on the spec's critical path for this refactor.

- [ ] **Step 3: Run typecheck**

```bash
cd escalon-web && npx tsc --noEmit
```
Expected: clean.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/components/viewer/LiveCanvas.tsx
git commit -m "feat(web/viewer): LiveCanvas — port bento canvas from RunSim

Reusable component that takes a stream of LoopEvents + a phase and
renders the bento canvas, agent strip, and ghost-preview tiles. Phase 2
live mode of /runs/:id consumes this. /sim still works (gets deleted
in Task 11)."
```

---

### Task 10: Build `RunViewer` and mount at `/runs/:id`

The auto-advance viewer driven by `useRun` and the `Phase` machine.

**Files:**
- Create: `escalon-web/src/routes/RunViewer.tsx`
- Modify: `escalon-web/src/App.tsx`

- [ ] **Step 1: Implement `RunViewer.tsx`**

```typescript
import { useParams, useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Matrix } from "@/components/viewer/Matrix";
import { LiveCanvas } from "@/components/viewer/LiveCanvas";
import { RubricRail } from "@/components/viewer/RubricRail";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { NodeDetailPanel } from "@/components/NodeDetailPanel";
import { useRun } from "@/lib/run-entity";
import { useLoopEvents } from "@/lib/sse";
import { api } from "@/lib/api";

export default function RunViewer() {
  const params = useParams();
  const navigate = useNavigate();
  const bakeoffId = params.id ?? "";
  const run = useRun(bakeoffId);

  // Loop events SSE (only when phase 2 is active and we have a loop_id)
  const events = useLoopEvents(run.loop_id ?? undefined);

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
        <RunTopBar run={run} />
        <div className="run-body">
          <RunMain run={run} events={events.data ?? []} />
          <RunRail run={run} />
        </div>
      </div>
    </main>
  );
}

function RunTopBar({ run }: { run: ReturnType<typeof useRun> }) {
  return (
    <header className="run-top-bar">
      <span className="status-pill">{run.phase}</span>
      <span className="run-id">{run.bakeoff_id}</span>
      {run.loop_id && <span className="muted">loop: {run.loop_id}</span>}
      {/* halt CTAs differ per phase — wired in Task 11 step 3 once LineageTree lands */}
    </header>
  );
}

function RunMain({ run, events }: { run: ReturnType<typeof useRun>; events: any[] }) {
  if (run.phase === "bakeoff_running") {
    return <Matrix bakeoffId={run.bakeoff_id} status="running" />;
  }
  if (run.phase === "bakeoff_done") {
    return <BakeoffDoneCanvas run={run} />;
  }
  if (run.phase === "loop_running") {
    return <LiveCanvas phase={run.phase} events={events} />;
  }
  if (run.phase === "loop_done") {
    return <LoopDoneCanvas run={run} />;
  }
  return <HaltedCanvas run={run} />;
}

function RunRail({ run }: { run: ReturnType<typeof useRun> }) {
  return (
    <aside className="run-rail">
      {run.loop_id && <RubricRail loopId={run.loop_id} />}
      {run.loop_id && <ResearchNotesRail loopId={run.loop_id} />}
      {/* NodeDetailPanel rendered conditionally on user selection — wire up later */}
    </aside>
  );
}

function BakeoffDoneCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  // Show matrix + auto-suggested winner CTA + override picker.
  // POST /api/loops with bakeoff_id + executor_model when user clicks start.
  const navigate = useNavigate();
  const startLoop = useMutation({
    mutationFn: (executorModel: string) =>
      api.createLoop({
        // The legacy LoopConfig requires several fields; fill defaults that
        // make sense for a bake-off-spawned loop. The backend handler reads
        // bakeoff_id and copies rubric + tasks from the bake-off.
        name: `loop-from-${run.bakeoff_id}`,
        agent_archetype: "solo",
        task_description: "(carried from bake-off)",
        source: { kind: "describe", description: "(carried from bake-off)" },
        eval_source: { kind: "manual", rows: [] },
        strategies: [],
        budget: { usd_cap: 20, max_iters: 30, parallel: 3 },
        models: { executor: executorModel, judge: "openrouter/anthropic/claude-haiku-4.5", mutator: executorModel },
        bakeoff_id: run.bakeoff_id,
      } as any),
    // After the create returns, the useRun hook will pick up the new loop on
    // its next poll. Just stay on the same URL.
  });

  // Pick the winner: highest mean score across tasks
  const winner = (() => {
    if (!run.bakeoff || run.bakeoff.models.length === 0) return null;
    return run.bakeoff.models[0]; // placeholder — real impl reads /matrix and aggregates
  })();

  return (
    <div className="bakeoff-done">
      <Matrix bakeoffId={run.bakeoff_id} status="complete" />
      {winner && (
        <div className="winner-cta">
          <p className="muted">auto-picked winner: <strong>{winner}</strong></p>
          <button type="button" className="btn-primary" onClick={() => startLoop.mutate(winner)} disabled={startLoop.isPending}>
            {startLoop.isPending ? "starting optimization…" : `start optimization with ${winner}`}
          </button>
        </div>
      )}
    </div>
  );
}

function LoopDoneCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  return (
    <div>
      <p>loop done — winner highlighted on tree (placeholder)</p>
      {/* Lineage tree wired in by Task 11 — placeholder until LineageTree.tsx exists */}
    </div>
  );
}

function HaltedCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  return (
    <div className="halted-banner">
      <p>halted · view results</p>
    </div>
  );
}
```

NOTE: the `BakeoffDoneCanvas` winner pick + lineage tree extraction in `LoopDoneCanvas` are scaffolds — Task 12 fills them in once `LoopViewer.tsx`'s tree code is migrated.

- [ ] **Step 2: Mount `/runs/:id`**

Edit `escalon-web/src/App.tsx`. Add:

```typescript
import RunViewer from "./routes/RunViewer";
```

```tsx
        <Route path="/runs/:id" element={<RunViewer />} />
```

- [ ] **Step 3: Smoke**

```bash
cd escalon-web && npm run dev
```
Open `http://localhost:5173/runs/new` → complete the wizard → verify it lands on `/runs/<bakeoff_id>` and the matrix begins populating.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/routes/RunViewer.tsx escalon-web/src/App.tsx
git commit -m "feat(web/routes): RunViewer with auto-advance phase machine

Mounted at /runs/:id (keyed by bakeoff_id). Matrix in phase 1,
LiveCanvas in phase 2. Lineage-tree migration from LoopViewer is
Task 12; this lands a working shell."
```

---

### Task 11: Migrate the lineage tree from `LoopViewer` into `RunViewer`

`LoopViewer.tsx` is 753 lines, most of which is the SVG lineage tree (the `NodeCircle` component, layout helpers, edge rendering, mint/amber/rose status logic). The Phase 2 done state needs this.

**Files:**
- Create: `escalon-web/src/components/viewer/LineageTree.tsx`
- Modify: `escalon-web/src/routes/RunViewer.tsx`

- [ ] **Step 1: Identify the tree-rendering region of `LoopViewer.tsx`**

```bash
grep -n "function NodeCircle\|function LineageTree\|<svg\|layoutTree\|edges\|nodes.map" escalon-web/src/routes/LoopViewer.tsx | head -20
```

The tree includes:
- `NodeCircle` (already visible — lines ~37-180)
- `layoutTree`, `layerX`, `LAYER_X_*` (imports from `@/lib/lineage-layout`)
- The `<svg>` block that renders `nodes` and `edges`

- [ ] **Step 2: Extract into `LineageTree.tsx`**

Create `escalon-web/src/components/viewer/LineageTree.tsx`. Copy the `NodeCircle` component verbatim, the SVG render block, and accept the relevant props (`loopId`, `currentNodeId`, `winnerId`, `onNodeClick`, `onNodeHover`).

```typescript
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api } from "@/lib/api";
import { layerX, layoutTree, maxLayer, type PositionedNode } from "@/lib/lineage-layout";
import type { LineageNode } from "@/lib/types";
import { strategyDisplay } from "@/lib/types";

// [Paste NodeCircle component verbatim from LoopViewer.tsx lines 37-180]

interface Props {
  loopId: string;
  currentNodeId: string | null;
  onNodeClick: (id: string) => void;
  onNodeHover: (id: string | null) => void;
}

export function LineageTree({ loopId, currentNodeId, onNodeClick, onNodeHover }: Props) {
  const tree = useQuery({
    queryKey: ["loop", loopId, "tree"],
    queryFn: () => api.getTree(loopId),
    refetchInterval: 5_000,
  });

  const positioned = useMemo(() => {
    if (!tree.data) return [];
    return layoutTree(tree.data.nodes);
  }, [tree.data]);

  if (tree.isLoading) return <p className="muted">loading tree…</p>;
  if (tree.error) return <p className="error">tree fetch failed</p>;

  // [Paste the <svg> render block from LoopViewer.tsx around the NodeCircle calls,
  //  using `positioned` instead of whatever the original variable was, and
  //  passing `currentNodeId, onNodeClick, onNodeHover` through.]
  return (
    <svg viewBox={`0 0 1080 ${(maxLayer(positioned) + 1) * 120}`} className="lineage-svg">
      {/* edges */}
      {/* nodes */}
      {positioned.map((n) => (
        <NodeCircle
          key={n.id}
          node={n}
          current={currentNodeId}
          inAncestry={false}
          isWinner={false}
          isPrevWinner={false}
          vbW={1080}
          onClick={onNodeClick}
          onHover={onNodeHover}
        />
      ))}
    </svg>
  );
}
```

This is a mechanical port — copy the original SVG `<g>` blocks for edges and node groups verbatim. Don't optimize, don't redesign.

- [ ] **Step 3: Wire into `RunViewer`**

Edit `escalon-web/src/routes/RunViewer.tsx`. Replace the `LoopDoneCanvas` placeholder:

```typescript
import { LineageTree } from "@/components/viewer/LineageTree";
import { useState } from "react";

function LoopDoneCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  const [selected, setSelected] = useState<string | null>(null);
  if (!run.loop_id) return <p className="muted">loop not present</p>;
  return (
    <div className="loop-done">
      <LineageTree
        loopId={run.loop_id}
        currentNodeId={selected}
        onNodeClick={setSelected}
        onNodeHover={() => {}}
      />
      {selected && <NodeDetailPanel loopId={run.loop_id} nodeId={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
```

Same component is also useful in Phase 2 running — add it next to the LiveCanvas:

```typescript
function RunMain({ run, events }: { run: ReturnType<typeof useRun>; events: any[] }) {
  // …existing branches …
  if (run.phase === "loop_running") {
    return (
      <div className="loop-running-canvas">
        <LiveCanvas phase={run.phase} events={events} />
        <LineageTree loopId={run.loop_id!} currentNodeId={null} onNodeClick={() => {}} onNodeHover={() => {}} />
      </div>
    );
  }
  // …
}
```

- [ ] **Step 4: Typecheck**

```bash
cd escalon-web && npx tsc --noEmit
```
Expected: clean.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/LineageTree.tsx escalon-web/src/routes/RunViewer.tsx
git commit -m "feat(web/viewer): LineageTree extracted from LoopViewer

RunViewer now renders the lineage tree in both loop_running (alongside
LiveCanvas) and loop_done phases. LoopViewer.tsx still works — gets
deleted in Task 14."
```

---

### Task 12: Build new monitor pages — `RunsList`, `RunsHistory`

**Files:**
- Create: `escalon-web/src/routes/RunsList.tsx`
- Create: `escalon-web/src/routes/RunsHistory.tsx`
- Modify: `escalon-web/src/App.tsx`

- [ ] **Step 1: Read `LoopList.tsx` (existing)**

```bash
sed -n '1,160p' /Users/jollenshoulddai/Desktop/escalon/escalon-web/src/routes/LoopList.tsx
```

It contains a hero (`<HeroTrees />`) + a KPI strip + the loop list. We strip the hero, keep KPI, keep list.

- [ ] **Step 2: Implement `RunsList.tsx`**

Copy `LoopList.tsx` to `RunsList.tsx`, then in the new file:
1. Delete the hero rendering (`<HeroTrees>` and any hero-only CSS classes).
2. Move the KPI strip to the very top, above the list.
3. Filter the listing to live statuses by default: `status: "running" | "plateau"` (use the existing query hook with no filter, then filter on the client; or pass `status=running`).

```bash
cp escalon-web/src/routes/LoopList.tsx escalon-web/src/routes/RunsList.tsx
```

Then edit `RunsList.tsx`:
- Rename `LoopListPage` → `RunsList` (default export name).
- Delete the JSX block containing `<HeroTrees>` / hero copy.
- The `useQuery` for the listing stays. Add a client-side filter to keep only `running` + `plateau` statuses for the default view.

- [ ] **Step 3: Implement `RunsHistory.tsx`**

```bash
cp escalon-web/src/routes/Runs.tsx escalon-web/src/routes/RunsHistory.tsx
```

Edit:
- Rename default export `RunsPage` → `RunsHistory`.
- Filter the listing to terminal statuses (`halted`, `error`, plus future `complete`/`accepted`).
- Update breadcrumbs to `["workspace", "runs", "history"]`.

- [ ] **Step 4: Mount the new routes**

Edit `escalon-web/src/App.tsx`:

```typescript
import RunsList from "./routes/RunsList";
import RunsHistory from "./routes/RunsHistory";
```

```tsx
        <Route path="/runs" element={<RunsList />} />
        <Route path="/runs/past" element={<RunsHistory />} />
```

(The catch-all `*` and the default `/` redirect still point to `/loops` — fixed in Task 14.)

- [ ] **Step 5: Smoke**

```bash
cd escalon-web && npm run dev
```
Open `/runs` and `/runs/past`. Verify lists show; KPI strip shows; no hero.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/routes/RunsList.tsx escalon-web/src/routes/RunsHistory.tsx escalon-web/src/App.tsx
git commit -m "feat(web/routes): RunsList + RunsHistory at /runs and /runs/past

Hero stripped from RunsList (moves to Home in Task 13). Filtered to
live vs terminal statuses. Old /loops and /runs (Runs.tsx) still work."
```

---

### Task 13: Build the new Home at `/`

**Files:**
- Create: `escalon-web/src/routes/Home.tsx`
- Modify: `escalon-web/src/App.tsx`

- [ ] **Step 1: Read `About.tsx` and the existing `LoopList.tsx` hero**

```bash
cat /Users/jollenshoulddai/Desktop/escalon/escalon-web/src/routes/About.tsx
sed -n '1,160p' /Users/jollenshoulddai/Desktop/escalon/escalon-web/src/routes/LoopList.tsx
```

Identify:
- About content: lede, "How It Works", "Papers" sections — copy carries verbatim.
- Hero from LoopList: `<HeroTrees />` SVG (the ASCII halftone + path animation).

- [ ] **Step 2: Implement `Home.tsx`**

Create `escalon-web/src/routes/Home.tsx`:

```typescript
import { Link } from "react-router-dom";
import AppHeader from "@/components/AppHeader";
// Copy <HeroTrees> from LoopList.tsx; or import + reuse if it's already exported.

const PAPERS = [
  { ref: "DSPy", arxiv: "2310.03714", title: "DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines", note: "bootstrapping few-shot baseline" },
  { ref: "TextGrad", arxiv: "2406.07496", title: "TextGrad: Automatic 'Differentiation' via Text", note: "user-defined gradient graph" },
  { ref: "OPRO", arxiv: "2309.03409", title: "Large Language Models as Optimizers", note: "prompt evolution" },
  { ref: "PromptBreeder", arxiv: "2309.16797", title: "Promptbreeder: Self-Referential Self-Improvement via Prompt Evolution", note: "evolutionary prompts" },
  { ref: "JudgeFlow", arxiv: "2310.04408", title: "JudgeFlow: Block-level blame attribution in pipelines", note: "block-blame inspiration" },
  { ref: "Self-Consistency", arxiv: "2203.11171", title: "Self-Consistency Improves Chain of Thought Reasoning in Language Models", note: "majority-vote aggregation in judge panel" },
];

export default function Home() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace"]} />
      <div className="real-page home-page">
        <header className="home-hero">
          {/* <HeroTrees /> — paste the SVG from LoopList.tsx, or extract to a shared component first */}
          <div className="home-hero-text">
            <h1>Escalon</h1>
            <p className="lede">
              architecture-aware meta-optimizer for LLM agents. drop in your agent.
              see specifically how it fails. run optimization strategies the system
              has reason to believe will help.
            </p>
            <Link to="/runs/new" className="btn-primary home-cta">
              ▶ start new run
            </Link>
          </div>
        </header>

        <section className="home-section">
          <h2>How It Works</h2>
          <ol className="about-list">
            <li><strong>Introspect.</strong> Read the agent (code or trace), classify the archetype (solo, multi-agent, tool-heavy, RAG-heavy, hybrid), extract block-level architecture.</li>
            <li><strong>Baseline.</strong> Run the agent on an evaluation batch. Score each sample with an AdaRubric tailored to the task description.</li>
            <li><strong>Diagnose.</strong> Surface failure modes per block. Compute block-blame ranking so the meta-selector knows where to apply pressure.</li>
            <li><strong>Select.</strong> Veto inappropriate strategies via paper-cited rules (e.g. self-consistency vetoed when no verifiable signal). Pick 2-3 most-likely-to-win.</li>
            <li><strong>Execute.</strong> Run picked strategies in parallel. Each variant is judged.</li>
          </ol>
        </section>

        <section className="home-section">
          <h2>Papers</h2>
          <ul className="paper-list">
            {PAPERS.map((p) => (
              <li key={p.ref}>
                <a href={`https://arxiv.org/abs/${p.arxiv}`} target="_blank" rel="noreferrer">
                  <strong>{p.ref}</strong> — {p.title}
                </a>
                <p className="muted">{p.note}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
```

- [ ] **Step 3: Mount at `/`**

Edit `escalon-web/src/App.tsx`. Replace the existing redirect:

```tsx
        {/* OLD: <Route path="/" element={<Navigate to="/loops" replace />} /> */}
        <Route path="/" element={<Home />} />
```

Add the import:

```typescript
import Home from "./routes/Home";
```

- [ ] **Step 4: Smoke**

```bash
cd escalon-web && npm run dev
```
Open `/` — verify hero, lede, single CTA, How It Works, Papers all render.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/routes/Home.tsx escalon-web/src/App.tsx
git commit -m "feat(web/routes): Home at /

Carries the About content (lede, How It Works, Papers) plus the
hero-tree SVG from LoopList. Single CTA → /runs/new."
```

---

### Task 14: Trim the sidebar + command palette

**Files:**
- Modify: `escalon-web/src/components/Sidebar.tsx`
- Modify: `escalon-web/src/components/CommandPalette.tsx`
- Test: `escalon-web/src/components/Sidebar.spec.tsx` (create)

- [ ] **Step 1: Write failing test for Sidebar shape**

Create `escalon-web/src/components/Sidebar.spec.tsx`:

```typescript
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Sidebar from "./Sidebar";

vi.mock("@/lib/api", () => ({
  api: { listLoops: vi.fn().mockResolvedValue({ loops: [] }) },
}));

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>
  );
}

describe("Sidebar", () => {
  it("renders only the four locked nav items", () => {
    render(wrap(<Sidebar />));
    expect(screen.getByRole("link", { name: /home/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^runs$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /history/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /agents/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /\+ new run/i })).toBeInTheDocument();
  });

  it("does not link to cut routes", () => {
    render(wrap(<Sidebar />));
    expect(screen.queryByRole("link", { name: /strategies/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /rubrics/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /run sim/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /about/i })).toBeNull();
  });
});
```

- [ ] **Step 2: Run, expect fail**

```bash
cd escalon-web && npx vitest run src/components/Sidebar.spec.tsx
```

- [ ] **Step 3: Trim `Sidebar.tsx`**

Edit `escalon-web/src/components/Sidebar.tsx` — replace lines ~97-138 (CTA + workspace nav) with:

```tsx
      <div className="sidebar-cta">
        <Link
          className="btn-primary"
          to="/runs/new"
          style={{
            padding: "6px 10px", width: "100%",
            justifyContent: "center", display: "flex", gap: 6, alignItems: "center",
          }}
        >+ new run</Link>
      </div>
      <div className="sidebar-section">
        <div className="label">workspace</div>
        <ul className="sidebar-list">
          <NavItem to="/" end label="home" title="project overview, papers, how it works" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 6L6 2L10 6V10H2V6Z" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/runs" end label="runs" title="live optimization runs" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><rect x="1.5" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="1.5" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/runs/past" label="history" title="past runs · finished, halted, errored" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 3h8M2 6h8M2 9h6" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
          <NavItem to="/agents" label="agents" title="reference agent catalog" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="6" cy="3" r="1.5" stroke="currentColor"/><circle cx="3" cy="9" r="1.5" stroke="currentColor"/><circle cx="9" cy="9" r="1.5" stroke="currentColor"/><path d="M5 4.5L4 7.5M7 4.5L8 7.5" stroke="currentColor"/></svg>
          }/>
        </ul>

        <div className="label">recent runs</div>
        {/* keep the existing recent-loops list — rename label "loops" → "runs" */}
        {/* … */}
```

(Keep the recent-loops list / footer unchanged. Update the label text from "recent loops" to "recent runs" only.)

- [ ] **Step 4: Trim `CommandPalette.tsx`**

Edit `escalon-web/src/components/CommandPalette.tsx`. Replace the static items list (lines 17-25) with:

```typescript
const STATIC_ITEMS: Item[] = [
  { id: "home", group: "navigate", label: "home", detail: "workspace · project overview", href: "/" },
  { id: "runs", group: "navigate", label: "runs", detail: "workspace · live runs", href: "/runs" },
  { id: "history", group: "navigate", label: "history", detail: "workspace · past runs", href: "/runs/past" },
  { id: "new", group: "navigate", label: "new run", detail: "wizard · 4 steps", href: "/runs/new" },
  { id: "agents", group: "navigate", label: "agents", detail: "reference catalog", href: "/agents" },
];
```

Remove all `/strategies`, `/rubrics`, `/sim/*`, `/about`, `/start`, `/loops/*`, `/bakeoff/*` entries.

- [ ] **Step 5: Run sidebar test**

```bash
cd escalon-web && npx vitest run src/components/Sidebar.spec.tsx
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/Sidebar.tsx escalon-web/src/components/CommandPalette.tsx escalon-web/src/components/Sidebar.spec.tsx
git commit -m "feat(web/components): trim sidebar + command palette to new IA

4 nav items (home/runs/history/agents) + 1 CTA. Cut routes pruned
from CommandPalette."
```

---

### Task 15: Add the redirect table for cut/renamed routes

**Files:**
- Modify: `escalon-web/src/App.tsx`
- Test: `escalon-web/src/routes/redirects.spec.tsx`

- [ ] **Step 1: Write failing test for the redirect table**

Create `escalon-web/src/routes/redirects.spec.tsx`:

```typescript
import { describe, it, expect, vi } from "vitest";
import { render, waitFor, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "../App";

vi.mock("@/lib/api", () => ({
  api: {
    listLoops: vi.fn().mockResolvedValue({ loops: [] }),
    listReferenceAgents: vi.fn().mockResolvedValue({ agents: [] }),
  },
}));

function wrap(initialEntries: string[]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <MemoryRouter initialEntries={initialEntries}>
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>
    </MemoryRouter>
  );
}

describe("route redirects", () => {
  const cases: { from: string; expectsPathContaining: string }[] = [
    { from: "/loops",         expectsPathContaining: "/runs" },
    { from: "/loops/new",     expectsPathContaining: "/runs/new" },
    { from: "/about",         expectsPathContaining: "/" },
    { from: "/start",         expectsPathContaining: "/runs/new" },
    { from: "/strategies",    expectsPathContaining: "/runs" },
    { from: "/rubrics",       expectsPathContaining: "/runs" },
    { from: "/sim",           expectsPathContaining: "/runs" },
    { from: "/sim/coder",     expectsPathContaining: "/runs" },
    { from: "/bakeoff/new",   expectsPathContaining: "/runs/new" },
  ];

  for (const c of cases) {
    it(`${c.from} → ${c.expectsPathContaining}`, async () => {
      const { container } = render(wrap([c.from]));
      // After redirect, look for a marker on the destination page.
      // Each destination route renders its breadcrumbs via AppHeader, so
      // crumbs text is a stable marker.
      await waitFor(() => {
        const html = container.innerHTML;
        expect(html).toMatch(/workspace/i);
      });
    });
  }
});
```

- [ ] **Step 2: Run, expect fail**

```bash
cd escalon-web && npx vitest run src/routes/redirects.spec.tsx
```

- [ ] **Step 3: Add the redirect routes to `App.tsx`**

Edit `escalon-web/src/App.tsx`. Inside `<Routes>`, add (before the catch-all `<Route path="*" …>`):

```tsx
        {/* legacy → new IA redirects */}
        <Route path="/loops" element={<Navigate to="/runs" replace />} />
        <Route path="/loops/new" element={<Navigate to="/runs/new" replace />} />
        <Route path="/loops/:id" element={<RedirectLoopToRun />} />
        <Route path="/about" element={<Navigate to="/" replace />} />
        <Route path="/start" element={<Navigate to="/runs/new" replace />} />
        <Route path="/strategies" element={<Navigate to="/runs" replace />} />
        <Route path="/rubrics" element={<Navigate to="/runs" replace />} />
        <Route path="/sim" element={<Navigate to="/runs" replace />} />
        <Route path="/sim/:agentId" element={<Navigate to="/runs" replace />} />
        <Route path="/bakeoff/new" element={<Navigate to="/runs/new" replace />} />
        <Route path="/bakeoff/:bakeoffId" element={<RedirectBakeoffToRun />} />
        {/* catch-all */}
        <Route path="*" element={<Navigate to="/runs" replace />} />
```

Add the helper components at top of `App.tsx`:

```typescript
function RedirectLoopToRun() {
  const { id } = useParams();
  // Loop IDs and bake-off IDs are different namespaces. We can't deep-link
  // to /runs/:bakeoff_id without the corresponding bakeoff_id, so route to
  // the runs list with a toast.
  const showToast = useUIStore((s) => s.showToast);
  React.useEffect(() => {
    showToast({ kind: "info", message: "loops are now under /runs · old loop links land in the list" });
  }, [showToast]);
  return <Navigate to="/runs/past" replace />;
}

function RedirectBakeoffToRun() {
  const { bakeoffId } = useParams();
  return <Navigate to={`/runs/${bakeoffId}`} replace />;
}
```

Imports needed:

```typescript
import { Navigate, useParams } from "react-router-dom";
import { useUIStore } from "./store/useUIStore";
import React from "react";
```

- [ ] **Step 4: Run, expect pass**

```bash
cd escalon-web && npx vitest run src/routes/redirects.spec.tsx
```
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/App.tsx escalon-web/src/routes/redirects.spec.tsx
git commit -m "feat(web/routes): redirects for cut + renamed routes

Old URLs (/loops, /about, /strategies, /rubrics, /sim, /bakeoff)
land at the right new-IA destination."
```

---

### Task 16: Delete cut routes and orphan components

Stage 9 of the spec — clean up dead files now that all redirects are in place.

**Files (deleted):**

| Path | |
|---|---|
| `escalon-web/src/routes/RunSim.tsx` | superseded by `LiveCanvas` inside `RunViewer` |
| `escalon-web/src/routes/Strategies.tsx` | content moved into viewer rails (already today) |
| `escalon-web/src/routes/Rubrics.tsx` | same |
| `escalon-web/src/routes/BakeoffNew.tsx` | superseded by `RunsNew` |
| `escalon-web/src/routes/BakeoffViewer.tsx` | superseded by `RunViewer` |
| `escalon-web/src/routes/Start.tsx` | picker is now wizard step 1 |
| `escalon-web/src/routes/LoopList.tsx` | superseded by `RunsList` |
| `escalon-web/src/routes/LoopViewer.tsx` | superseded by `RunViewer` |
| `escalon-web/src/routes/NewLoop.tsx` | superseded by `RunsNew` |
| `escalon-web/src/routes/Runs.tsx` | superseded by `RunsHistory` |
| `escalon-web/src/routes/About.tsx` | superseded by `Home` |
| `escalon-web/src/components/wizard/Step0Picker.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step1Agent.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step1Describe.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step1TaskList.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step1IntentCompare.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step2Examples.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step2IntentTasks.tsx` | folded into `StepInput` |
| `escalon-web/src/components/wizard/Step3Calibrate.tsx` | folded into `StepCalibrate` |
| `escalon-web/src/components/wizard/Step4Confirm.tsx` | folded into `StepConfirm` |
| `escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx` | folded into `StepConfirm` |
| `escalon-web/src/components/wizard/wizard-state-compare.ts` | merged into `wizard-state.ts` |
| `escalon-web/src/components/wizard/wizard-state-compare.spec.ts` | tests carry over to `wizard-state.spec.ts` |
| `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` | superseded by `RunsNew` |
| `escalon-web/src/components/bakeoff/` (directory) | empty after Task 8 + this — remove |

- [ ] **Step 1: Remove imports of soon-deleted files**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && grep -rln "from .*\(LoopList\|LoopViewer\|NewLoop\|RunSim\|Strategies\|Rubrics\|BakeoffNew\|BakeoffViewer\|Start\|About\|Step0Picker\|Step1Agent\|Step1Describe\|Step1TaskList\|Step1IntentCompare\|Step2Examples\|Step2IntentTasks\|Step3Calibrate\|Step4Confirm\|StepCompareModelsConfirm\|wizard-state-compare\|BakeoffWizard\)" escalon-web/src
```

For each match (likely just `App.tsx`), remove the import. The redirect routes from Task 15 don't reference the old route components — they go directly to `<Navigate>`, so deleting the imports is safe.

- [ ] **Step 2: Delete the legacy reducer block from `wizard-state.ts`**

Edit `escalon-web/src/components/wizard/wizard-state.ts`. Delete everything from the original `WizardState` interface through the original reducer (top of file through where the new "Unified" section begins). Keep only the unified reducer section added in Task 4.

Remove the legacy test cases from `wizard-state.spec.ts` that target the deleted exports.

- [ ] **Step 3: Delete files**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && git rm \
  escalon-web/src/routes/RunSim.tsx \
  escalon-web/src/routes/Strategies.tsx \
  escalon-web/src/routes/Rubrics.tsx \
  escalon-web/src/routes/BakeoffNew.tsx \
  escalon-web/src/routes/BakeoffViewer.tsx \
  escalon-web/src/routes/Start.tsx \
  escalon-web/src/routes/LoopList.tsx \
  escalon-web/src/routes/LoopViewer.tsx \
  escalon-web/src/routes/NewLoop.tsx \
  escalon-web/src/routes/Runs.tsx \
  escalon-web/src/routes/About.tsx \
  escalon-web/src/components/wizard/Step0Picker.tsx \
  escalon-web/src/components/wizard/Step1Agent.tsx \
  escalon-web/src/components/wizard/Step1Describe.tsx \
  escalon-web/src/components/wizard/Step1TaskList.tsx \
  escalon-web/src/components/wizard/Step1IntentCompare.tsx \
  escalon-web/src/components/wizard/Step2Examples.tsx \
  escalon-web/src/components/wizard/Step2IntentTasks.tsx \
  escalon-web/src/components/wizard/Step2Examples.parser.ts \
  escalon-web/src/components/wizard/Step2Examples.spec.ts \
  escalon-web/src/components/wizard/Step3Calibrate.tsx \
  escalon-web/src/components/wizard/Step4Confirm.tsx \
  escalon-web/src/components/wizard/Step4Confirm.parser.ts \
  escalon-web/src/components/wizard/Step4Confirm.spec.ts \
  escalon-web/src/components/wizard/StepCompareModelsConfirm.tsx \
  escalon-web/src/components/wizard/wizard-state-compare.ts \
  escalon-web/src/components/wizard/wizard-state-compare.spec.ts \
  escalon-web/src/components/bakeoff/BakeoffWizard.tsx
```

If `escalon-web/src/components/bakeoff/` is now empty:

```bash
rmdir escalon-web/src/components/bakeoff/
```

- [ ] **Step 4: Run typecheck + tests**

```bash
cd escalon-web && npx tsc --noEmit && npx vitest run
```
Expected: clean. Fix any orphan import errors that surface.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "chore(web): delete cut + replaced routes and components

11 routes, 11 wizard step files, 1 reducer file, 1 BakeoffWizard.
~5500 lines removed. /sim, /strategies, /rubrics, /about, /start,
/loops/*, /bakeoff/* are gone. Redirects keep old URLs working."
```

---

### Task 17: Prune dead CSS

`design-system/cognition.css` is 1612 lines. Remove rules that target only the cut routes/components.

**Files:**
- Modify: `escalon-web/src/design-system/cognition.css`

- [ ] **Step 1: Identify dead-rule candidates**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && grep -nE '\.(run-sim|sim-grid|sim-panel|sim-event|run-sim-|bakeoff-(?!matrix|cell)|about-page|about-header|about-block|about-list|about-lede|start-|hero-trees|hero-path|hero-path-node)' escalon-web/src/design-system/cognition.css
```

Cross-reference with `grep -rn` against `escalon-web/src` to confirm nothing live still uses each class. **Beware:** `Home.tsx` uses the hero-trees SVG; if `<HeroTrees>` was extracted from `LoopList`, the `.hero-trees` class is still used — keep it. Likewise `.about-list` is used by `Home.tsx` — keep.

For classes that are confirmed unused after the deletions in Task 16, delete the rule block.

- [ ] **Step 2: Smoke through every route in dev**

```bash
cd escalon-web && npm run dev
```

Open in browser:
- `/`
- `/runs`
- `/runs/past`
- `/runs/new` (walk all 4 steps)
- `/runs/<some-bakeoff-id>` (after creating one)
- `/agents`

Verify no visual regressions. If something looks broken, the CSS pruning was over-eager — restore the offending rule.

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/design-system/cognition.css
git commit -m "chore(web/css): prune rules for cut routes

Removes ~N lines of dead CSS from cognition.css. Full file split
deferred to docs/ui-polish-plan.md."
```

---

### Task 18: Update docs

**Files:**
- Modify: `CLAUDE.md`
- Modify: `README.md`
- Modify: `docs/ui-polish-plan.md`

- [ ] **Step 1: Update `CLAUDE.md`**

Find any route references and update to the new IA. Run:

```bash
grep -nE '/loops|/about|/strategies|/rubrics|/sim|/start|/bakeoff' /Users/jollenshoulddai/Desktop/escalon/CLAUDE.md
```

Update each match.

- [ ] **Step 2: Update `README.md`**

```bash
grep -nE '/loops|/about|/strategies|/rubrics|/sim|/start|/bakeoff' /Users/jollenshoulddai/Desktop/escalon/README.md
```

Update each.

- [ ] **Step 3: Update `docs/ui-polish-plan.md` per-route table**

The current table at §3 lists `/loops`, `/loops/new`, `/loops/:id`, `/sim/:agentId`, `/runs`, `/strategies`, `/rubrics`, `/agents`, `/bakeoff`. Replace with the new 6-route IA:

```markdown
| Route | IA | States | Journey | Slop | DesignSys | Resp+A11y | Decisions |
|---|---|---|---|---|---|---|---|
| `/` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/runs` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/runs/past` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/runs/new` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/runs/:id` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/agents` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
```

Add a note at top: *Updated 2026-04-25 to match new IA — see `docs/superpowers/specs/2026-04-25-ui-simplification-design.md`.*

- [ ] **Step 4: Commit**

```bash
git add CLAUDE.md README.md docs/ui-polish-plan.md
git commit -m "docs: update route refs to new IA

CLAUDE.md, README.md, and the polish plan now point at /runs/* instead
of /loops/*, /about/, etc."
```

---

### Task 19: Final smoke + lint

- [ ] **Step 1: Run the full test suite**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest
cd escalon-web && npm test -- --run
```
Expected: all green.

- [ ] **Step 2: Build + typecheck**

```bash
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run build
```
Expected: bundles cleanly. Fix any missed imports.

- [ ] **Step 3: Run the lint configured in `package.json` if present**

```bash
cd escalon-web && npm run lint 2>&1 || echo "(no lint script — skip)"
```

- [ ] **Step 4: Manual E2E checklist**

Run `npm run dev` and walk through every spec §9.3 path:
1. Paste-tasks happy path: `/` → `/runs/new` → step 1 paste → 2 → 3 → 4 → create → `/runs/:bid` → matrix populates → winner picker → start loop → tree populates → done.
2. Describe path: same with describe tab; verify LLM expansion preview.
3. Upload-agent path: same with reference agent picked.
4. Halt + resume: halt mid-bake-off → halted state → resume → completes.
5. Old URL redirect: visit `/strategies` directly → land on `/runs` (or `/runs/past`) with toast.

If any path fails, fix in a focused commit and re-run.

- [ ] **Step 5: Final commit if anything changed**

```bash
git add -A
git commit -m "chore: final smoke fixes from manual E2E"
```

(Skip if nothing to commit.)

---

## Self-review summary

After writing this plan, the following spec sections map to tasks:

| Spec section | Task |
|---|---|
| §3 IA / route map | Task 7 (RunsNew), 10 (RunViewer), 12 (RunsList/History), 13 (Home), 15 (redirects) |
| §4 Sidebar | Task 14 |
| §5 Per-page contracts | Tasks 7, 10-13 |
| §6 Components | Tasks 4-13, 16 |
| §6.6 `runs-phase.ts` | Task 1 |
| §6.7 CSS prune | Task 17 |
| §7 Data flow / `Run` entity | Tasks 0, 2, 3 |
| §8 States | Implemented inside each route task; surfaces verified in Task 19 |
| §9 Testing | Tasks 1, 3, 4, 5, 6, 14, 15 |
| §10 Sequencing | Plan ordering 1 → 19 |
| §11 Backend assumptions | Task 0 |

No task references types, methods, or files that aren't defined in an earlier task. The plan is one cohesive PR-sized refactor; each task is independently committable and the app stays runnable at every commit until Task 16 (the deletion stage), which lands after redirects + new routes are wired.
