# Live Loop Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix five live-loop UX issues — past-runs viewer dead-link, finite pending-step rail, axis-locked tree pan, stale home hero animation, and resume/export ergonomics.

**Architecture:** Frontend-only refactors plus one tiny backend additive endpoint (`GET /api/loops/{loop_id}`). Phase derivation reroutes `halted`/`error` loops to `loop_done`. `useRun` learns to accept loop ids by falling back through bakeoff lookup. `PipelineProgress` becomes an event-derived chip stream. `LineageTreeLive` collapses nested scroll into one pointer-driven pan surface. Home `TreeBackdrop` SVG y-coords climb monotonically; new `BestDeltaCounter` reads real loop deltas. `RunViewer` mounts the same live trio in `loop_done` phase, frozen, plus resume + export controls in the top bar.

**Tech Stack:** TypeScript strict, React 18, @tanstack/react-query, Vite, node:test (`npx tsx --test`), Python FastAPI (one new GET route), existing `cognition.css` design tokens.

---

## File Structure

### New files

| File | Responsibility |
|---|---|
| `escalon-web/src/lib/lineage-pan.ts` | Pure pan-clamp math (no React). Used by `LineageTreeLive`. |
| `escalon-web/src/lib/lineage-pan.spec.ts` | Tests for pan clamp + drag-state pure helpers. |
| `escalon-web/src/components/viewer/PipelineProgress.spec.ts` | Tests for `chipsFromEvents`. |
| `escalon-web/src/lib/run-entity.spec.ts` | Tests for `useRun` fallback logic via mocked api. |

### Modified files

| File | Change |
|---|---|
| `src/escalon/api/loops.py` | Add `GET /api/loops/{loop_id}` route (returns `LoopListEntry`-shaped JSON with `bakeoff_id`). |
| `escalon-web/src/lib/types.ts` | Add `bakeoff_id: string \| null` to `LoopListEntry`. |
| `escalon-web/src/lib/api.ts` | Add `api.getLoop(loopId)`. |
| `escalon-web/src/lib/runs-phase.ts` | Route loop `halted`/`error` to `loop_done`. |
| `escalon-web/src/lib/run-entity.ts` | Bakeoff-or-loop fallback in `useRun`. |
| `escalon-web/src/App.tsx` | Replace `/loops/:id` redirect target. |
| `escalon-web/src/routes/RunsList.tsx` | Navigate to `/runs/:id`. |
| `escalon-web/src/routes/RunsHistory.tsx` | Navigate to `/runs/:id`. |
| `escalon-web/src/lib/escalon-data.ts` | `PIPELINE_STEPS` becomes a step-id keyed metadata map (no fixed order). |
| `escalon-web/src/components/viewer/PipelineProgress.tsx` | Rewrite — chip stream from events. |
| `escalon-web/src/components/viewer/LineageTreeLive.tsx` | Single pan surface, pointer-drag. |
| `escalon-web/src/design-system/cognition.css` | Append iter-tag/divider rules + pan-viewport rules. Remove `.lvr-hscroll` and `.lvr-vscroll` blocks. |
| `escalon-web/src/routes/Home.tsx` | Edit `TreeBackdrop` Y-coords; add `BestDeltaCounter`. |
| `escalon-web/src/routes/RunViewer.tsx` | Top-bar resume/export buttons; loop_done branch swap; ExportPanel slide-in state. |

---

## Coordination

A parallel Claude is implementing `docs/superpowers/specs/2026-04-26-agentic-research-selector-design.md`. Conflict surface (per spec §10):

- **`escalon-web/src/lib/types.ts`** — they add new `EventKind` values; we add `bakeoff_id` to `LoopListEntry`. Different sections, mergeable.
- **`escalon-web/src/routes/RunViewer.tsx`** — they touched lines ~140-170 (loop_running branch) in their Task 16 (already merged). We touch lines ~115-125 (top bar) and ~170-187 (loop_done branch). Non-overlapping.
- **`escalon-web/src/components/viewer/ResearchNotesRail.tsx`** — only they touch.
- **`escalon-web/src/components/viewer/PipelineProgress.tsx`** — only we touch. Our `chipsFromEvents` MUST keep mapping `discovery_*` and `strategy_proposed` to the active iter's `select` step (preserved in Task 7 below).

If you rebase on top of agentic-selector branch, expect a single merge conflict in the `RunViewer.tsx` import block; resolve by keeping the union of imports.

---

## Task 1: Backend — `GET /api/loops/{loop_id}` returns single loop record

**Files:**
- Modify: `src/escalon/api/loops.py:559-650` (the existing list-loops handler block; add a new sibling `@router.get("/{loop_id}")` route)

**Why:** `useRun` will need to look up a loop by id when the URL param is a loop id rather than a bakeoff id. Today only `listLoops` and `listLoopsByBakeoff` exist. We need the entry shape (with `bakeoff_id`) for a single id.

- [ ] **Step 1: Read the existing list-loops handler to copy its row→entry projection logic**

```bash
sed -n '559,650p' src/escalon/api/loops.py
```

Note the row-to-`LoopListEntry` projection: status derivation from `halt_reason`, sparse field mapping (`baseline_score`, `best_score`, etc.). We will reuse this exact projection.

- [ ] **Step 2: Add the new route after the existing `@router.get("")` handler ends**

Add this block immediately after the `list_loops` handler closes (find the closing `}` / `return {...}` and insert after):

```python
@router.get("/{loop_id}")
async def get_loop(loop_id: str) -> dict:
    """Single loop record by id, shaped like a list entry (includes bakeoff_id).

    Used by the frontend useRun() fallback when the URL param is a loop id
    rather than a bakeoff id. Idempotent. 404 if loop not found.
    """
    from fastapi import HTTPException

    with _conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, agent_id, name, agent_archetype, mode, started_at, "
            "halt_reason, halted_at, baseline_score, best_score, layers, "
            "iters, score_by_layer_json, cost_usd, tokens_total, bakeoff_id "
            "FROM loops WHERE id = ?",
            (loop_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="loop_not_found")

    if row["halt_reason"] is None:
        status_val = "running"
    elif row["halt_reason"] == "plateau":
        status_val = "plateau"
    elif row["halt_reason"] == "error":
        status_val = "error"
    else:
        status_val = "halted"

    score_by_layer = json.loads(row["score_by_layer_json"]) if row["score_by_layer_json"] else []
    delta = (row["best_score"] or 0.0) - (row["baseline_score"] or 0.0)

    return {
        "id": row["id"],
        "name": row["name"],
        "agent_archetype": row["agent_archetype"],
        "status": status_val,
        "baseline_score": row["baseline_score"] or 0.0,
        "best_score": row["best_score"] or 0.0,
        "delta": delta,
        "layers": row["layers"] or 0,
        "iters": row["iters"] or 0,
        "started_at": row["started_at"],
        "halt_reason": row["halt_reason"],
        "score_by_layer": score_by_layer,
        "cost_usd": row["cost_usd"],
        "tokens_total": row["tokens_total"],
        "bakeoff_id": row["bakeoff_id"],
    }
```

If the existing list-loops handler uses different field names or projection logic, mirror it exactly — don't introduce drift. The goal is field parity so `LoopListEntry` deserializes cleanly.

- [ ] **Step 3: Verify the SELECT clause matches the loops-table schema**

```bash
grep -nE "CREATE TABLE.*loops|bakeoff_id|halt_reason|score_by_layer" src/escalon/loop/storage.py | head -20
```

If any column in the SELECT above doesn't exist (e.g. `bakeoff_id` is missing from the schema), the next step fails. Stop and update the SELECT to drop the missing column, returning `null` for `bakeoff_id` instead.

- [ ] **Step 4: Smoke test — start the API, hit the endpoint with a known loop id**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
PYTHONPATH=src python -m uvicorn escalon.api.app:app --port 8001 &
sleep 2
LOOP_ID=$(curl -s http://localhost:8001/api/loops?limit=1 | python -c "import sys,json; r=json.load(sys.stdin); print(r['loops'][0]['id'] if r['loops'] else '')")
if [ -z "$LOOP_ID" ]; then echo "no loops in DB — create one or skip this smoke test"; else
  curl -s "http://localhost:8001/api/loops/$LOOP_ID" | python -m json.tool
fi
kill %1 2>/dev/null
```

Expected: JSON body with `id`, `bakeoff_id`, `status`, etc. matching the entry shape. If 404, that loop doesn't exist; pick a real id from `listLoops`.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/loops.py
git commit -m "feat(api): GET /api/loops/{loop_id} for single-loop lookup"
```

---

## Task 2: Frontend — `bakeoff_id` on `LoopListEntry` + `api.getLoop()`

**Files:**
- Modify: `escalon-web/src/lib/types.ts:13-28` (add `bakeoff_id` to `LoopListEntry`)
- Modify: `escalon-web/src/lib/api.ts:107-160` (add `getLoop` method)

- [ ] **Step 1: Add `bakeoff_id` to the `LoopListEntry` interface**

Edit `escalon-web/src/lib/types.ts`. Find:

```ts
export interface LoopListEntry {
  id: string;
  name: string | null;
  agent_archetype: Archetype;
  status: LoopStatus;
  baseline_score: number;
  best_score: number;
  delta: number;
  layers: number;
  iters: number;
  started_at: string; // ISO
  halt_reason: string | null;
  score_by_layer: number[];
  cost_usd?: number;
  tokens_total?: number;
}
```

Replace with:

```ts
export interface LoopListEntry {
  id: string;
  name: string | null;
  agent_archetype: Archetype;
  status: LoopStatus;
  baseline_score: number;
  best_score: number;
  delta: number;
  layers: number;
  iters: number;
  started_at: string; // ISO
  halt_reason: string | null;
  score_by_layer: number[];
  cost_usd?: number;
  tokens_total?: number;
  bakeoff_id?: string | null;
}
```

The optional `?` lets older list-loops responses (without `bakeoff_id`) still deserialize while we wait for the backend to roll. Future code may treat it as required after backend lands.

- [ ] **Step 2: Add `getLoop` to the api object**

Edit `escalon-web/src/lib/api.ts`. After line 144 (after `resume` method, before `halt`), insert:

```ts
  getLoop(loopId: string) {
    return http<LoopListEntry>("GET", `/api/loops/${loopId}`);
  },
```

(`LoopListEntry` is already imported at the top of `api.ts`. If not, add to the imports.)

- [ ] **Step 3: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/lib/types.ts escalon-web/src/lib/api.ts
git commit -m "feat(api): LoopListEntry.bakeoff_id + api.getLoop()"
```

---

## Task 3: Frontend — `runs-phase.ts` routes halted/error loops to `loop_done`

**Files:**
- Modify: `escalon-web/src/lib/runs-phase.ts:21-35`

**Why:** The current derivation sends both bakeoff-halted and loop-halted/error to phase `"halted"`, which renders an empty `<HaltedCanvas />`. We want loop-terminal states to render the same frozen viewer UI as a finished `loop_done` would. Reserve `"halted"` for the bakeoff-halted-before-loop case.

- [ ] **Step 1: Read the current derivation**

```bash
cat escalon-web/src/lib/runs-phase.ts
```

- [ ] **Step 2: Update `derivePhase` body**

Replace the body of `derivePhase` (lines 21-35) with:

```ts
export function derivePhase(
  bakeoff: BakeoffShape,
  loop: LoopShape | null,
): Phase {
  // Bakeoff-level halt/error: never reached the loop. Use the existing halted UI.
  if (bakeoff.status === "halted" || bakeoff.status === "error") return "halted";

  if (loop) {
    if (loop.status === "running" || loop.status === "plateau") return "loop_running";
    // halted, error, or any other terminal status: render the frozen live trio.
    return "loop_done";
  }

  if (bakeoff.status === "complete") return "bakeoff_done";
  return "bakeoff_running";
}
```

- [ ] **Step 3: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/lib/runs-phase.ts
git commit -m "fix(phase): route halted/error loops to loop_done"
```

---

## Task 4: Frontend — `useRun` accepts loop ids via fallback

**Files:**
- Create: `escalon-web/src/lib/run-entity.spec.ts`
- Modify: `escalon-web/src/lib/run-entity.ts`

**Why:** Today `useRun(id)` calls `getBakeoff(id)` first. When `id` is a loop id (e.g. user clicks past-runs row), the bakeoff lookup 404s and the page renders "run not found". The fallback: if bakeoff lookup fails, try `api.getLoop(id)`; on success, fetch its `bakeoff_id` parent.

- [ ] **Step 1: Write the failing test for the fallback**

Create `escalon-web/src/lib/run-entity.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  resolveRunIds,
  type ResolveRunInput,
  type ResolveRunIds,
} from "./run-entity.ts";

test("resolveRunIds: bakeoff lookup hit returns canonical pair", () => {
  const input: ResolveRunInput = {
    urlId: "bk-1",
    bakeoff: { id: "bk-1", status: "complete" },
    loop: null,
    bakeoffError: null,
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.bakeoff_id, "bk-1");
  assert.equal(result.loop_id, null);
  assert.equal(result.kind, "bakeoff");
});

test("resolveRunIds: bakeoff 404, loop hit returns derived bakeoff_id", () => {
  const input: ResolveRunInput = {
    urlId: "lp-9",
    bakeoff: null,
    loop: { id: "lp-9", bakeoff_id: "bk-2", status: "halted" },
    bakeoffError: { kind: "not_found" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.bakeoff_id, "bk-2");
  assert.equal(result.loop_id, "lp-9");
  assert.equal(result.kind, "loop");
});

test("resolveRunIds: bakeoff 404, loop 404 returns not_found", () => {
  const input: ResolveRunInput = {
    urlId: "x-0",
    bakeoff: null,
    loop: null,
    bakeoffError: { kind: "not_found" },
    loopError: { kind: "not_found" },
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "not_found");
});

test("resolveRunIds: bakeoff 5xx (non-404) does NOT fall through to loop lookup", () => {
  const input: ResolveRunInput = {
    urlId: "bk-x",
    bakeoff: null,
    loop: null,
    bakeoffError: { kind: "error", message: "500 Internal" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.kind, "error");
});

test("resolveRunIds: loop without bakeoff_id renders kind=loop with bakeoff_id=null", () => {
  const input: ResolveRunInput = {
    urlId: "lp-orphan",
    bakeoff: null,
    loop: { id: "lp-orphan", bakeoff_id: null, status: "halted" },
    bakeoffError: { kind: "not_found" },
    loopError: null,
  };
  const result: ResolveRunIds = resolveRunIds(input);
  assert.equal(result.bakeoff_id, null);
  assert.equal(result.loop_id, "lp-orphan");
  assert.equal(result.kind, "loop");
});
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd escalon-web && npx tsx --test src/lib/run-entity.spec.ts
```

Expected: FAIL with `resolveRunIds is not a function` (or similar — the symbol doesn't exist yet).

- [ ] **Step 3: Implement `resolveRunIds` as a pure helper in `run-entity.ts`**

Edit `escalon-web/src/lib/run-entity.ts`. At the top of the file (after imports, before `Run` interface), insert:

```ts
// ── Pure id-resolution helper (testable, no React) ────────────

export interface ResolveRunInput {
  urlId: string;
  bakeoff: { id: string; status: string } | null;
  loop: { id: string; bakeoff_id: string | null | undefined; status: string } | null;
  bakeoffError: { kind: "not_found" | "error"; message?: string } | null;
  loopError: { kind: "not_found" | "error"; message?: string } | null;
}

export type ResolveRunIds =
  | { kind: "bakeoff"; bakeoff_id: string; loop_id: null }
  | { kind: "loop"; bakeoff_id: string | null; loop_id: string }
  | { kind: "not_found" }
  | { kind: "error"; message: string };

export function resolveRunIds(input: ResolveRunInput): ResolveRunIds {
  if (input.bakeoff) {
    return { kind: "bakeoff", bakeoff_id: input.bakeoff.id, loop_id: null };
  }
  if (input.bakeoffError && input.bakeoffError.kind !== "not_found") {
    return { kind: "error", message: input.bakeoffError.message ?? "bakeoff lookup failed" };
  }
  if (input.loop) {
    return { kind: "loop", bakeoff_id: input.loop.bakeoff_id ?? null, loop_id: input.loop.id };
  }
  if (input.loopError && input.loopError.kind === "not_found") {
    return { kind: "not_found" };
  }
  if (input.loopError) {
    return { kind: "error", message: input.loopError.message ?? "loop lookup failed" };
  }
  // Bakeoff 404'd, loop fetch hasn't returned yet → treat as not_found terminal state once both queries settle.
  return { kind: "not_found" };
}
```

- [ ] **Step 4: Run the tests — verify pass**

```bash
cd escalon-web && npx tsx --test src/lib/run-entity.spec.ts
```

Expected: all 5 tests pass.

- [ ] **Step 5: Wire `resolveRunIds` into `useRun`**

Replace the body of `useRun` (lines 17-51) with:

```ts
export function useRun(urlId: string): Run & { isLoading: boolean; error: unknown } {
  const bakeoffQ = useQuery({
    queryKey: ["bakeoff", urlId],
    queryFn: () => api.getBakeoff(urlId),
    retry: (failureCount, err: any) => {
      // Don't retry on 404 — the fallback below handles it.
      if (err?.status === 404) return false;
      return failureCount < 2;
    },
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "running" || s === "proposing" ? POLL_BAKEOFF_MS : false;
    },
  });

  const bakeoffIs404 = (bakeoffQ.error as any)?.status === 404;

  const loopFallbackQ = useQuery({
    queryKey: ["loop-by-id", urlId],
    queryFn: () => api.getLoop(urlId),
    enabled: bakeoffIs404,
    retry: false,
  });

  const ids = resolveRunIds({
    urlId,
    bakeoff: bakeoffQ.data ?? null,
    loop: loopFallbackQ.data ?? null,
    bakeoffError: bakeoffQ.error
      ? { kind: bakeoffIs404 ? "not_found" : "error", message: String(bakeoffQ.error) }
      : null,
    loopError: loopFallbackQ.error
      ? {
          kind: (loopFallbackQ.error as any)?.status === 404 ? "not_found" : "error",
          message: String(loopFallbackQ.error),
        }
      : null,
  });

  const canonicalBakeoffId = ids.kind === "bakeoff" ? ids.bakeoff_id
    : ids.kind === "loop" ? ids.bakeoff_id
    : null;

  // Re-fetch the canonical bakeoff if we arrived via loop fallback and it differs from urlId.
  const canonicalBakeoffQ = useQuery({
    queryKey: ["bakeoff", canonicalBakeoffId],
    queryFn: () => api.getBakeoff(canonicalBakeoffId!),
    enabled: !!canonicalBakeoffId && canonicalBakeoffId !== urlId,
  });

  const lookupLoop = (canonicalBakeoffQ.data ?? bakeoffQ.data)?.status === "complete";
  const loopQ = useQuery({
    queryKey: ["loops", "by-bakeoff", canonicalBakeoffId ?? urlId],
    queryFn: () => api.listLoopsByBakeoff(canonicalBakeoffId ?? urlId),
    enabled: lookupLoop,
    refetchInterval: (q) => {
      const top = q.state.data?.loops[0];
      return top && (top.status === "running" || top.status === "plateau") ? POLL_LOOP_MS : false;
    },
  });

  const bakeoff = canonicalBakeoffQ.data ?? bakeoffQ.data ?? null;
  // Prefer the by-bakeoff list result (live). Fall back to the loop-fallback query for terminal loops without a bakeoff scan.
  const loop = loopQ.data?.loops[0] ?? loopFallbackQ.data ?? null;
  const phase: Phase = bakeoff
    ? derivePhase(bakeoff, loop)
    : ids.kind === "loop"
    ? "loop_done"
    : "bakeoff_running";

  return {
    bakeoff_id: canonicalBakeoffId ?? urlId,
    loop_id: loop?.id ?? null,
    phase,
    bakeoff,
    loop,
    isLoading: bakeoffQ.isLoading || (bakeoffIs404 && loopFallbackQ.isLoading),
    error:
      ids.kind === "error"
        ? new Error(ids.message)
        : ids.kind === "not_found" && !bakeoffQ.isLoading && !loopFallbackQ.isLoading
        ? new Error("run not found")
        : null,
  };
}
```

Make sure `import { resolveRunIds } from "./run-entity.ts";` isn't needed (it's the same file). Make sure `import { api } from "./api.ts";` already covers `api.getLoop`.

- [ ] **Step 6: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

If `http<T>` returns errors with a `.status` property, the cast `(err as any)?.status` works. If the existing `ApiError` has a typed status, prefer importing it and narrowing properly. Look for `ApiError` in `api.ts` — if present, use:

```ts
import { ApiError } from "./api.ts";
const bakeoffIs404 = bakeoffQ.error instanceof ApiError && bakeoffQ.error.status === 404;
```

- [ ] **Step 7: Commit**

```bash
git add escalon-web/src/lib/run-entity.ts escalon-web/src/lib/run-entity.spec.ts
git commit -m "feat(run-entity): bakeoff-or-loop fallback in useRun"
```

---

## Task 5: Frontend — `App.tsx` `/loops/:id` redirects to `/runs/:id`

**Files:**
- Modify: `escalon-web/src/App.tsx:15-18, 53`

- [ ] **Step 1: Read current routing**

```bash
cat escalon-web/src/App.tsx
```

Note line 15-18 has `RedirectBakeoffToRun` — same pattern needed for loop ids.

- [ ] **Step 2: Add `RedirectLoopToRun` component**

Edit `escalon-web/src/App.tsx`. Find:

```tsx
function RedirectBakeoffToRun() {
  const { bakeoffId } = useParams();
  return <Navigate to={`/runs/${bakeoffId ?? ""}`} replace />;
}
```

Add this component immediately after:

```tsx
function RedirectLoopToRun() {
  const { id } = useParams();
  return <Navigate to={`/runs/${id ?? ""}`} replace />;
}
```

- [ ] **Step 3: Replace the dead `/loops/:id` redirect**

Find:

```tsx
<Route path="/loops/:id" element={<Navigate to="/runs/past" replace />} />
```

Replace with:

```tsx
<Route path="/loops/:id" element={<RedirectLoopToRun />} />
```

- [ ] **Step 4: Type-check + smoke**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

Manually: `npm run dev`, navigate to `/loops/some-id` — browser URL should rewrite to `/runs/some-id`. (No real loop needed; the redirect is upstream of the lookup.)

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/App.tsx
git commit -m "fix(routing): /loops/:id redirects to /runs/:id (not /runs/past)"
```

---

## Task 6: Frontend — `RunsList` and `RunsHistory` navigate to `/runs/:id`

**Files:**
- Modify: `escalon-web/src/routes/RunsList.tsx:58-61`
- Modify: `escalon-web/src/routes/RunsHistory.tsx:57`

- [ ] **Step 1: Update `RunsList.onRowClick`**

Edit `escalon-web/src/routes/RunsList.tsx`. Find:

```tsx
  const onRowClick = (l: LoopListEntry) => {
    pushRecent(l.id);
    navigate(`/loops/${l.id}`);
  };
```

Replace with:

```tsx
  const onRowClick = (l: LoopListEntry) => {
    pushRecent(l.id);
    navigate(`/runs/${l.id}`);
  };
```

- [ ] **Step 2: Update `RunsHistory` row click**

Edit `escalon-web/src/routes/RunsHistory.tsx:57`. Find:

```tsx
              <tr key={l.id} onClick={() => navigate(`/loops/${l.id}`)} style={{ cursor: "pointer" }}>
```

Replace with:

```tsx
              <tr key={l.id} onClick={() => navigate(`/runs/${l.id}`)} style={{ cursor: "pointer" }}>
```

- [ ] **Step 3: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/routes/RunsList.tsx escalon-web/src/routes/RunsHistory.tsx
git commit -m "fix(routing): RunsList + RunsHistory navigate to /runs/:id"
```

---

## Task 7: Frontend — `escalon-data.ts` `PIPELINE_STEPS` becomes a step-id map

**Files:**
- Modify: `escalon-web/src/lib/escalon-data.ts:402-412`

**Why:** The new rail derives chips from events dynamically. We don't iterate `PIPELINE_STEPS` as an ordered list anymore. We look up step metadata (label + desc) by step id. Convert to a map. Preserve the existing `PIPELINE_STEPS` array export for any callers that still want the canonical first-iter sequence.

- [ ] **Step 1: Read current shape**

```bash
sed -n '396,420p' escalon-web/src/lib/escalon-data.ts
```

- [ ] **Step 2: Add the new `STEP_META` map and keep the array export**

Edit `escalon-web/src/lib/escalon-data.ts`. After the existing `PIPELINE_STEPS` array (line 412), append:

```ts
// Step metadata keyed by step id. The chip stream uses this to look up label/desc per chip.
export const STEP_META: Record<string, PipelineStep> = Object.fromEntries(
  PIPELINE_STEPS.map((s) => [s.id, s]),
);

// New step that can appear only as the trailing cap when a loop terminates.
STEP_META["return"] = { id: "return", label: "return", desc: "improved agent + before/after" };
```

(`return` already exists in the array, so this `STEP_META["return"]` line is idempotent — included so future readers can see the cap step is intentionally part of the metadata map.)

- [ ] **Step 3: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/lib/escalon-data.ts
git commit -m "feat(escalon-data): STEP_META map keyed by step id"
```

---

## Task 8: Frontend — Rewrite `PipelineProgress` (chipsFromEvents + stream JSX)

**Files:**
- Create: `escalon-web/src/components/viewer/PipelineProgress.spec.ts`
- Modify: `escalon-web/src/components/viewer/PipelineProgress.tsx`

**Why:** Per spec §subsystem 2. Today's component pre-renders 9 pending chips. New: derive chip list from events.

- [ ] **Step 1: Write the failing tests for `chipsFromEvents`**

Create `escalon-web/src/components/viewer/PipelineProgress.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { chipsFromEvents, type RailChip } from "./PipelineProgress.tsx";
import type { LoopEvent } from "@/lib/types";

function evt(kind: LoopEvent["kind"], sequence_id: number, data: Record<string, unknown> = {}): LoopEvent {
  return { kind, sequence_id, ts: new Date(sequence_id * 1000).toISOString(), data };
}

test("chipsFromEvents: empty events yields setup-introspect running", () => {
  const chips = chipsFromEvents([], { halted: false });
  assert.equal(chips.length, 1);
  assert.equal(chips[0].groupKey, "setup");
  assert.equal(chips[0].stepId, "introspect");
  assert.equal(chips[0].state, "running");
});

test("chipsFromEvents: archetype_detected → introspect done, baseline running", () => {
  const events = [evt("baseline_scored", 1)]; // proxy — archetype_detected may not be in the union
  const chips = chipsFromEvents(events, { halted: false });
  // Should produce setup chips marked done where evidence exists.
  const setupDone = chips.filter((c) => c.groupKey === "setup" && c.state === "done");
  assert.ok(setupDone.length >= 2, `expected at least introspect+baseline done, got ${setupDone.length}`);
});

test("chipsFromEvents: full setup events produce 4 done setup chips", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const setup = chips.filter((c) => c.groupKey === "setup");
  assert.equal(setup.length, 4);
  assert.deepEqual(setup.map((c) => c.stepId), ["introspect", "baseline", "rubric", "score"]);
  assert.deepEqual(setup.map((c) => c.state), ["done", "done", "done", "done"]);
});

test("chipsFromEvents: iteration_start opens a new iter group with diagnose running", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
    evt("iteration_start", 3, { iter_n: 1 }),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 1);
  assert.equal(iter1[0].stepId, "diagnose");
  assert.equal(iter1[0].state, "running");
});

test("chipsFromEvents: full iter cycle produces 5 chips ending with score done", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
    evt("iteration_start", 3, { iter_n: 1 }),
    evt("diagnosis_done", 4),
    evt("strategy_picked", 5),
    evt("variant_built", 6),
    evt("variant_scored", 7),
    evt("variant_accepted", 8),
    evt("layer_advanced", 9),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 5);
  assert.deepEqual(iter1.map((c) => c.stepId), ["diagnose", "select", "execute", "compare", "score"]);
  assert.deepEqual(iter1.map((c) => c.state), ["done", "done", "done", "done", "done"]);
});

test("chipsFromEvents: discovery_started/strategy_proposed within iter map to select chip", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
    evt("discovery_started", 4, { query: "chain of verification" }),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const select = chips.find((c) => c.groupKey === "iter:1" && c.stepId === "select");
  assert.ok(select, "expected select chip in iter:1");
  // Without strategy_picked yet, select is still running.
  assert.equal(select!.state, "running");
});

test("chipsFromEvents: out-of-order events get sorted by sequence_id", () => {
  const events = [
    evt("layer_advanced", 9),
    evt("iteration_start", 3, { iter_n: 1 }),
    evt("baseline_scored", 1),
    evt("variant_accepted", 8),
    evt("rubric_evolved", 2),
    evt("diagnosis_done", 4),
    evt("strategy_picked", 5),
    evt("variant_built", 6),
    evt("variant_scored", 7),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  // After sorting, the same final state as the previous test:
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 5);
  assert.equal(iter1[iter1.length - 1].state, "done");
});

test("chipsFromEvents: halted=true appends return cap", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
  ];
  const chips = chipsFromEvents(events, { halted: true });
  const returnCap = chips[chips.length - 1];
  assert.equal(returnCap.groupKey, "return");
  assert.equal(returnCap.stepId, "return");
  assert.equal(returnCap.state, "done");
});

test("chipsFromEvents: multi-iter — iter:2 starts after layer_advanced + iteration_start", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
    evt("strategy_picked", 4),
    evt("variant_built", 5),
    evt("variant_scored", 6),
    evt("variant_accepted", 7),
    evt("layer_advanced", 8),
    evt("iteration_start", 9, { iter_n: 2 }),
    evt("diagnosis_done", 10),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter2 = chips.filter((c) => c.groupKey === "iter:2");
  assert.equal(iter2.length, 2);
  assert.deepEqual(iter2.map((c) => c.stepId), ["diagnose", "select"]);
  assert.equal(iter2[0].state, "done");
  assert.equal(iter2[1].state, "running");
});
```

- [ ] **Step 2: Run tests to verify they fail (no `chipsFromEvents` yet)**

```bash
cd escalon-web && npx tsx --test src/components/viewer/PipelineProgress.spec.ts
```

Expected: fails — `chipsFromEvents is not exported`.

- [ ] **Step 3: Rewrite `PipelineProgress.tsx`**

Replace the entire contents of `escalon-web/src/components/viewer/PipelineProgress.tsx` with:

```tsx
import { useEffect, useMemo, useRef } from "react";
import type { LoopEvent } from "@/lib/types";
import { STEP_META } from "@/lib/escalon-data";

export type ChipState = "running" | "done";
export interface RailChip {
  groupKey: string;       // "setup" | `iter:${n}` | "return"
  stepId: string;         // "introspect" | ... | "return"
  state: ChipState;
}

const SETUP_STEPS: ReadonlyArray<string> = ["introspect", "baseline", "rubric", "score"];
const ITER_STEPS: ReadonlyArray<string> = ["diagnose", "select", "execute", "compare", "score"];

interface DeriveOpts {
  halted: boolean;
}

export function chipsFromEvents(rawEvents: LoopEvent[], opts: DeriveOpts): RailChip[] {
  const events = [...rawEvents].sort((a, b) => a.sequence_id - b.sequence_id);

  // Setup tracking ──
  const setupDone: Record<string, boolean> = {
    introspect: false, baseline: false, rubric: false, score: false,
  };

  // Per-iter tracking ──
  type IterState = { n: number; done: Record<string, boolean>; runningStep: string | null };
  const iters: IterState[] = [];

  let setupClosed = false;

  for (const e of events) {
    switch (e.kind) {
      case "baseline_scored":
        // Closes introspect, baseline, and the setup-score chip together.
        setupDone.introspect = true;
        setupDone.baseline = true;
        setupDone.score = true;
        break;
      case "rubric_evolved":
      case "rubric_evolution_failed":
      case "rubric_evolution_pending":
      case "rubric_evolution_rejected":
        setupDone.rubric = true;
        break;
      case "iteration_start": {
        setupClosed = true;
        const n = (e.data?.iter_n as number) ?? iters.length + 1;
        iters.push({
          n,
          done: { diagnose: false, select: false, execute: false, compare: false, score: false },
          runningStep: "diagnose",
        });
        break;
      }
      case "diagnosis_done": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.diagnose = true;
        cur.runningStep = "select";
        break;
      }
      case "strategy_picked": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.select = true;
        cur.runningStep = "execute";
        break;
      }
      case "discovery_started":
      case "discovery_finding":
      case "discovery_completed":
      case "strategy_proposed": {
        // Agentic-selector tool calls: keep `select` chip in flight.
        const cur = iters[iters.length - 1];
        if (!cur) break;
        if (!cur.done.select) cur.runningStep = "select";
        break;
      }
      case "variant_built":
      case "variant_build_failed":
        // execute starts (or stays running)
        // No-op: the chip enters running on strategy_picked.
        break;
      case "variant_scored": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.execute = true;
        cur.runningStep = "compare";
        break;
      }
      case "variant_accepted":
      case "variant_rejected": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.compare = true;
        cur.runningStep = "score";
        break;
      }
      case "layer_advanced": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.score = true;
        cur.runningStep = null;
        break;
      }
      default:
        break;
    }
  }

  // Build chip list ──
  const chips: RailChip[] = [];

  // Setup chips: emit introspect always (running on first paint, done if any setup evidence).
  for (const stepId of SETUP_STEPS) {
    if (setupDone[stepId]) {
      chips.push({ groupKey: "setup", stepId, state: "done" });
    } else if (!setupClosed && stepId === "introspect") {
      // First paint, no events: introspect chip is "running" as the implicit start.
      chips.push({ groupKey: "setup", stepId, state: "running" });
    }
    // Otherwise: don't emit (no pending state).
  }

  // Iter chips
  for (const iter of iters) {
    for (const stepId of ITER_STEPS) {
      if (iter.done[stepId]) {
        chips.push({ groupKey: `iter:${iter.n}`, stepId, state: "done" });
      } else if (iter.runningStep === stepId) {
        chips.push({ groupKey: `iter:${iter.n}`, stepId, state: "running" });
      }
    }
  }

  // Return cap
  if (opts.halted) {
    chips.push({ groupKey: "return", stepId: "return", state: "done" });
  }

  return chips;
}

interface Props {
  events: LoopEvent[];
  halted?: boolean;
}

export function PipelineProgress({ events, halted = false }: Props) {
  const chips = useMemo(() => chipsFromEvents(events, { halted }), [events, halted]);
  const doneCount = chips.filter((c) => c.state === "done").length;
  const runningStep = chips.find((c) => c.state === "running");
  const fillPct = chips.length > 1 ? (doneCount / (chips.length - 1)) * 100 : 0;

  const scrollerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scrollerRef.current;
    if (!el) return;
    el.scrollTo({ left: el.scrollWidth, behavior: "smooth" });
  }, [chips.length]);

  // Group rendering: walk chips, emit per-group dividers + iter tags ──
  type Group = { key: string; tag: string | null; chips: RailChip[] };
  const groups: Group[] = [];
  for (const c of chips) {
    if (groups.length === 0 || groups[groups.length - 1].key !== c.groupKey) {
      const tag = c.groupKey === "setup" ? "setup"
        : c.groupKey === "return" ? null
        : c.groupKey.replace("iter:", "iter ");
      groups.push({ key: c.groupKey, tag, chips: [c] });
    } else {
      groups[groups.length - 1].chips.push(c);
    }
  }

  return (
    <div className="lvr-pipeline">
      <div className="lvr-pipeline-stream-scroller" ref={scrollerRef}>
        <div className="lvr-pipeline-inner">
          <div className="lvr-pipeline-track-bg" />
          <div
            className="lvr-pipeline-track-fill"
            style={{ width: `${fillPct}%` }}
          />
          <div className="lvr-pipeline-stream">
            {groups.map((g, gi) => (
              <div key={g.key} className="lvr-pipeline-group">
                {g.tag && <span className="lvr-pipeline-iter-tag">{g.tag}</span>}
                {gi > 0 && <div className="lvr-pipeline-divider" aria-hidden />}
                <div className="lvr-pipeline-group-chips">
                  {g.chips.map((c, i) => (
                    <div key={`${g.key}:${c.stepId}:${i}`} className={`lvr-pipeline-step ${c.state}`}>
                      <div className="lvr-pipeline-marker">
                        {c.state === "done" ? "✓" : "•"}
                      </div>
                      <div className="lvr-pipeline-label">
                        {STEP_META[c.stepId]?.label ?? c.stepId}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      {runningStep && (
        <div className="lvr-pipeline-active">
          <div className="lvr-pipeline-active-lbl">in flight</div>
          <div className="lvr-pipeline-active-name">
            {STEP_META[runningStep.stepId]?.label ?? runningStep.stepId}
          </div>
          <div className="lvr-pipeline-active-desc">
            {STEP_META[runningStep.stepId]?.desc ?? ""}
          </div>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Run tests — verify pass**

```bash
cd escalon-web && npx tsx --test src/components/viewer/PipelineProgress.spec.ts
```

Expected: all 9 tests pass.

- [ ] **Step 5: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

If you see "Property 'halted' does not exist on type 'IntrinsicAttributes'" anywhere `<PipelineProgress />` is used, that's the next task wiring it up.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/components/viewer/PipelineProgress.tsx escalon-web/src/components/viewer/PipelineProgress.spec.ts
git commit -m "feat(viewer): infinite chip-stream PipelineProgress with halt cap"
```

---

## Task 9: Frontend — `cognition.css` rail stream styles

**Files:**
- Modify: `escalon-web/src/design-system/cognition.css:4436-4530`

**Why:** New JSX needs `.lvr-pipeline-stream`, `.lvr-pipeline-stream-scroller`, `.lvr-pipeline-group`, `.lvr-pipeline-iter-tag`, `.lvr-pipeline-divider`, `.lvr-pipeline-group-chips`. Existing dot/marker rules stay.

- [ ] **Step 1: Append rules at the end of the existing pipeline block (after line 4530)**

Find the line ending the pipeline rules (the closing `}` of `.lvr-pipeline-active-desc`). Add immediately after:

```css
/* Stream layout for the chip rail (replaces the fixed grid). */
.lvr-pipeline-stream-scroller {
  overflow-x: auto;
  overflow-y: hidden;
  scrollbar-width: none;
}
.lvr-pipeline-stream-scroller::-webkit-scrollbar { display: none; }

.lvr-pipeline-stream {
  display: flex;
  align-items: flex-start;
  gap: 0;
  position: relative;
  z-index: 1;
  padding-top: 14px; /* room for iter tags above the dot row */
}
.lvr-pipeline-group {
  display: flex;
  align-items: stretch;
  position: relative;
}
.lvr-pipeline-iter-tag {
  position: absolute;
  top: -10px;
  left: 8px;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--color-text-muted);
  pointer-events: none;
}
.lvr-pipeline-divider {
  width: 1px;
  align-self: stretch;
  background: var(--color-border);
  opacity: 0.6;
  margin: 4px 8px 0;
  min-height: 36px;
}
.lvr-pipeline-group-chips {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 0 8px;
}
.lvr-pipeline-group-chips .lvr-pipeline-step {
  min-width: 64px;
}
```

- [ ] **Step 2: Smoke — build + dev server**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

```bash
cd escalon-web && npm run dev
```

Open http://localhost:5173, navigate to a live or sim run (`/runs/sim/loop`), confirm the rail chips render in a stream with iter tags and dividers between groups. Stop the dev server when done.

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/design-system/cognition.css
git commit -m "feat(css): pipeline-stream layout rules"
```

---

## Task 10: Frontend — Extract `lineage-pan.ts` clamp helpers + spec

**Files:**
- Create: `escalon-web/src/lib/lineage-pan.ts`
- Create: `escalon-web/src/lib/lineage-pan.spec.ts`

- [ ] **Step 1: Write the failing tests**

Create `escalon-web/src/lib/lineage-pan.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { clampPan, computeAutoScrollTarget, type PanBounds, type PanState } from "./lineage-pan.ts";

const stage = (w: number, h: number) => ({ stageWidth: w, stageHeight: h });

test("clampPan: stage larger than viewport, x clamps to [-(stage-vw), 0]", () => {
  const bounds: PanBounds = { ...stage(1000, 500), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: 0, y: 0 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: -700, y: -400 }, bounds), { x: -600, y: -300 });
  assert.deepEqual(clampPan({ x: 500, y: 500 }, bounds), { x: 0, y: 0 });
});

test("clampPan: stage smaller than viewport, both axes clamp to 0 (no pan needed)", () => {
  const bounds: PanBounds = { ...stage(200, 100), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -50, y: -30 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: 100, y: 100 }, bounds), { x: 0, y: 0 });
});

test("clampPan: stage equals viewport, only x=0,y=0 is valid", () => {
  const bounds: PanBounds = { ...stage(400, 200), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -10, y: -10 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: 10, y: 10 }, bounds), { x: 0, y: 0 });
});

test("clampPan: only horizontal axis overflows", () => {
  const bounds: PanBounds = { ...stage(800, 100), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -200, y: -50 }, bounds), { x: -200, y: 0 });
  assert.deepEqual(clampPan({ x: -500, y: 50 }, bounds), { x: -400, y: 0 });
});

test("computeAutoScrollTarget: pans so spineTopY sits at viewportOffsetY", () => {
  const bounds: PanBounds = { ...stage(1000, 600), viewportWidth: 400, viewportHeight: 300 };
  const target = computeAutoScrollTarget({
    bounds,
    latestLayerX: 800,
    spineTopY: 200,
    viewportOffsetX: 100,
    viewportOffsetY: 60,
  });
  assert.deepEqual(target, { x: -700, y: -140 });
});

test("computeAutoScrollTarget: clamps to bounds", () => {
  const bounds: PanBounds = { ...stage(500, 400), viewportWidth: 400, viewportHeight: 300 };
  const target = computeAutoScrollTarget({
    bounds,
    latestLayerX: 200,
    spineTopY: 50,
    viewportOffsetX: 100,
    viewportOffsetY: 60,
  });
  // Desired x = 100 - 200 = -100, clamped to [-(500-400), 0] = [-100, 0]. -100 is the floor exactly.
  assert.deepEqual(target, { x: -100, y: 0 });
});

test("PanState type roundtrip", () => {
  const s: PanState = { x: -10, y: -20 };
  assert.equal(s.x, -10);
  assert.equal(s.y, -20);
});
```

- [ ] **Step 2: Run tests — verify fail**

```bash
cd escalon-web && npx tsx --test src/lib/lineage-pan.spec.ts
```

Expected: fail — `clampPan is not exported`.

- [ ] **Step 3: Implement helpers**

Create `escalon-web/src/lib/lineage-pan.ts`:

```ts
export interface PanState {
  x: number;
  y: number;
}

export interface PanBounds {
  stageWidth: number;
  stageHeight: number;
  viewportWidth: number;
  viewportHeight: number;
}

export function clampPan(pan: PanState, bounds: PanBounds): PanState {
  const minX = Math.min(0, bounds.viewportWidth - bounds.stageWidth);
  const minY = Math.min(0, bounds.viewportHeight - bounds.stageHeight);
  return {
    x: Math.max(minX, Math.min(0, pan.x)),
    y: Math.max(minY, Math.min(0, pan.y)),
  };
}

export interface AutoScrollInput {
  bounds: PanBounds;
  latestLayerX: number;     // x-coord of the rightmost spine/run node in stage coords
  spineTopY: number;        // y-coord of the topmost spine node in stage coords
  viewportOffsetX: number;  // desired x position of the latest layer within the viewport
  viewportOffsetY: number;  // desired y position of the spine top within the viewport
}

export function computeAutoScrollTarget(input: AutoScrollInput): PanState {
  const desired: PanState = {
    x: input.viewportOffsetX - input.latestLayerX,
    y: input.viewportOffsetY - input.spineTopY,
  };
  return clampPan(desired, input.bounds);
}

export const DRAG_THRESHOLD_PX = 4;
export const AUTO_SCROLL_LOCKOUT_MS = 2000;
```

- [ ] **Step 4: Run tests — verify pass**

```bash
cd escalon-web && npx tsx --test src/lib/lineage-pan.spec.ts
```

Expected: all 7 tests pass.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/lib/lineage-pan.ts escalon-web/src/lib/lineage-pan.spec.ts
git commit -m "feat(lineage-pan): clamp + auto-scroll helpers"
```

---

## Task 11: Frontend — `LineageTreeLive` single pan surface

**Files:**
- Modify: `escalon-web/src/components/viewer/LineageTreeLive.tsx`

**Why:** Replace nested h+v scroll with one positioned stage transformed by pan state.

- [ ] **Step 1: Replace component implementation**

Open `escalon-web/src/components/viewer/LineageTreeLive.tsx`. Replace the entire file with:

```tsx
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  layoutLineage,
  type LineageInput,
  type LineageNodePosition,
} from "@/lib/lineage-layout";
import {
  clampPan,
  computeAutoScrollTarget,
  DRAG_THRESHOLD_PX,
  AUTO_SCROLL_LOCKOUT_MS,
  type PanBounds,
  type PanState,
} from "@/lib/lineage-pan";
import { LineageDetailPanel } from "./LineageDetailPanel";
import { MetaStateBar } from "./MetaStateBar";
import type { SimMetaPeriods } from "@/lib/sim-data";

interface Props {
  nodes: LineageInput[];
  meta: SimMetaPeriods;
  labels: Record<string, { strategy?: string; target?: string; rationale?: string }>;
  initialSelected?: string | null;
}

const COL_X = 180;
const COL_GAP = 200;
const TOP_Y = 80;
const SCORE_GAP = 50;
const RUN_OFFSET = 40;
const VIEWPORT_OFFSET_X = 120;
const VIEWPORT_OFFSET_Y = 60;

function nodeHalfWidth(kind: LineageNodePosition["kind"]): number {
  switch (kind) {
    case "veto": return 16;
    case "root": return 22;
    default:     return 26;
  }
}
function nodeHalfHeight(kind: LineageNodePosition["kind"]): number {
  switch (kind) {
    case "veto": return 7;
    case "root": return 10;
    default:     return 14;
  }
}

export function LineageTreeLive({ nodes, meta, labels, initialSelected }: Props) {
  const positioned = useMemo(
    () =>
      layoutLineage(nodes, {
        topY: TOP_Y,
        gap: SCORE_GAP,
        columnX: COL_X,
        columnGap: COL_GAP,
        runOffsetY: RUN_OFFSET,
      }),
    [nodes],
  );

  const layerCount = useMemo(
    () => Math.max(0, ...positioned.map((n) => n.layer)) + 1,
    [positioned],
  );

  const stageWidth = COL_X + layerCount * COL_GAP + COL_GAP / 2;
  const stageHeight = useMemo(
    () => Math.max(700, ...positioned.map((n) => n.y + 60)),
    [positioned],
  );

  const spineTopY = useMemo(() => {
    const ys = positioned
      .filter((n) => n.kind === "spine" || n.kind === "run")
      .map((n) => n.y);
    return ys.length > 0 ? Math.min(...ys) : TOP_Y;
  }, [positioned]);

  const latestLayerX = COL_X + (layerCount - 1) * COL_GAP;

  const [selectedId, setSelectedId] = useState<string | null>(initialSelected ?? null);
  const selected = positioned.find((n) => n.id === selectedId) ?? null;

  // Pan state ──
  const viewportRef = useRef<HTMLDivElement>(null);
  const [viewportSize, setViewportSize] = useState({ w: 0, h: 0 });
  const [pan, setPan] = useState<PanState>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const dragStart = useRef<{ pointerX: number; pointerY: number; panX: number; panY: number } | null>(null);
  const dragMoved = useRef(false);
  const lastUserInputAt = useRef<number>(0);

  const bounds: PanBounds = {
    stageWidth,
    stageHeight,
    viewportWidth: viewportSize.w,
    viewportHeight: viewportSize.h,
  };

  // Track viewport size ──
  useLayoutEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setViewportSize({ w: el.clientWidth, h: el.clientHeight });
    });
    ro.observe(el);
    setViewportSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  // Auto-scroll on new content if user hasn't input recently ──
  useEffect(() => {
    if (viewportSize.w === 0 || viewportSize.h === 0) return;
    const elapsed = performance.now() - lastUserInputAt.current;
    if (elapsed < AUTO_SCROLL_LOCKOUT_MS && lastUserInputAt.current !== 0) return;
    const target = computeAutoScrollTarget({
      bounds,
      latestLayerX,
      spineTopY,
      viewportOffsetX: VIEWPORT_OFFSET_X,
      viewportOffsetY: VIEWPORT_OFFSET_Y,
    });
    setPan(target);
  }, [latestLayerX, spineTopY, viewportSize.w, viewportSize.h]);

  // Pointer handlers ──
  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    // Don't start a drag from inside an interactive node — its onClick handles selection.
    // We still register the drag start so movement past threshold takes over.
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragStart.current = {
      pointerX: e.clientX,
      pointerY: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };
    dragMoved.current = false;
  }

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    const ds = dragStart.current;
    if (!ds) return;
    const dx = e.clientX - ds.pointerX;
    const dy = e.clientY - ds.pointerY;
    if (!dragMoved.current && Math.hypot(dx, dy) < DRAG_THRESHOLD_PX) return;
    dragMoved.current = true;
    if (!isDragging) setIsDragging(true);
    setPan(clampPan({ x: ds.panX + dx, y: ds.panY + dy }, bounds));
    lastUserInputAt.current = performance.now();
  }

  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    try {
      (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {
      // ignore — pointer may already be released
    }
    dragStart.current = null;
    // Release isDragging on next animation frame so synthetic click sees the value.
    requestAnimationFrame(() => setIsDragging(false));
  }

  function onWheel(e: React.WheelEvent<HTMLDivElement>) {
    e.preventDefault();
    setPan(clampPan({ x: pan.x - e.deltaX, y: pan.y - e.deltaY }, bounds));
    lastUserInputAt.current = performance.now();
  }

  return (
    <div className="lvr-tree-wrap">
      <div
        className="lvr-pan-viewport"
        ref={viewportRef}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onWheel={onWheel}
        style={{ cursor: isDragging ? "grabbing" : "grab" }}
      >
        <div
          className="lvr-pan-stage"
          style={{
            width: stageWidth,
            height: stageHeight,
            transform: `translate3d(${pan.x}px, ${pan.y}px, 0)`,
            transition: isDragging ? "none" : "transform 380ms cubic-bezier(0.22, 1, 0.36, 1)",
          }}
        >
          <MetaStateBar
            layerCount={layerCount}
            columnX={COL_X}
            columnGap={COL_GAP}
            meta={meta}
          />
          <svg
            className="lvr-chart"
            width={stageWidth}
            height={stageHeight}
            viewBox={`0 0 ${stageWidth} ${stageHeight}`}
          >
            {Array.from({ length: layerCount }).map((_, i) => {
              const x = COL_X + i * COL_GAP;
              return (
                <line
                  key={`axis-${i}`}
                  className="lvr-axis-line"
                  x1={x}
                  y1={20}
                  x2={x}
                  y2={stageHeight - 40}
                />
              );
            })}

            <SpineBus positioned={positioned} />
            <VetoTraces positioned={positioned} />

            <g className="lvr-stage">
              {positioned.map((n) => (
                <NodeBox
                  key={n.id}
                  node={n}
                  selected={n.id === selectedId}
                  onClick={() => {
                    if (dragMoved.current) return; // don't select after a drag
                    setSelectedId(n.id === selectedId ? null : n.id);
                  }}
                />
              ))}
            </g>
          </svg>
          <LayerLabels positioned={positioned} layerCount={layerCount} meta={meta} stageWidth={stageWidth} />
        </div>
      </div>

      {selected && (
        <LineageDetailPanel
          node={selected}
          labels={labels}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}

function SpineBus({ positioned }: { positioned: LineageNodePosition[] }) {
  const spine = positioned
    .filter((n) => n.kind === "root" || n.kind === "spine")
    .sort((a, b) => a.layer - b.layer);
  const run = positioned.find((n) => n.kind === "run");

  const segments: Array<{ d: string; plateau: boolean }> = [];
  for (let i = 1; i < spine.length; i++) {
    const a = spine[i - 1];
    const b = spine[i];
    const ax = a.x + nodeHalfWidth(a.kind);
    const bx = b.x - nodeHalfWidth(b.kind);
    const midX = (a.x + b.x) / 2;
    const isPlateau = !!b.plateau || a.y === b.y;
    const d = isPlateau
      ? `M ${ax} ${a.y} L ${bx} ${b.y}`
      : `M ${ax} ${a.y} L ${midX} ${a.y} L ${midX} ${b.y} L ${bx} ${b.y}`;
    segments.push({ d, plateau: isPlateau });
  }

  return (
    <g>
      {segments.map((s, i) => (
        <path
          key={`bus-${i}`}
          className={`lvr-bus-spine ${s.plateau ? "plateau" : ""}`}
          d={s.d}
        />
      ))}
      {run && spine.length > 0 && (() => {
        const prev = spine[spine.length - 1];
        const ax = prev.x + nodeHalfWidth(prev.kind);
        const bx = run.x - nodeHalfWidth(run.kind);
        const midX = (prev.x + run.x) / 2;
        const d = prev.y === run.y
          ? `M ${ax} ${prev.y} L ${bx} ${run.y}`
          : `M ${ax} ${prev.y} L ${midX} ${prev.y} L ${midX} ${run.y} L ${bx} ${run.y}`;
        return <path className="lvr-bus-run" d={d} />;
      })()}
    </g>
  );
}

function VetoTraces({ positioned }: { positioned: LineageNodePosition[] }) {
  const vetoes = positioned.filter((n) => n.kind === "veto");
  return (
    <g>
      {vetoes.map((v) => {
        const parent = positioned
          .filter((p) => (p.kind === "spine" || p.kind === "root") && p.layer === v.layer - 1)
          .sort((a, b) => b.layer - a.layer)[0];
        if (!parent) return null;
        const ax = parent.x + nodeHalfWidth(parent.kind);
        const bx = v.x - nodeHalfWidth(v.kind);
        const midX = (parent.x + v.x) / 2;
        const d = parent.y === v.y
          ? `M ${ax} ${parent.y} L ${bx} ${v.y}`
          : `M ${ax} ${parent.y} L ${midX} ${parent.y} L ${midX} ${v.y} L ${bx} ${v.y}`;
        return <path key={`veto-${v.id}`} className="lvr-trace-veto" d={d} />;
      })}
    </g>
  );
}

function NodeBox({
  node,
  selected,
  onClick,
}: {
  node: LineageNodePosition;
  selected: boolean;
  onClick: () => void;
}) {
  const hw = nodeHalfWidth(node.kind);
  const hh = nodeHalfHeight(node.kind);
  const x = node.x - hw;
  const y = node.y - hh;
  const w = hw * 2;
  const h = hh * 2;

  const cls = [
    "lvr-box",
    node.kind,
    node.plateau ? "plateau" : "",
    selected ? "selected" : "",
  ].filter(Boolean).join(" ");

  const score = node.score == null ? "···" : node.score.toFixed(2);

  return (
    <g className={`lvr-node l${node.layer}`} style={{ cursor: "pointer" }} onClick={onClick}>
      <rect className={cls} x={x} y={y} width={w} height={h} rx={2} ry={2} />
      <text
        className={`lvr-val ${node.kind}${node.plateau ? " plateau" : ""}`}
        x={node.x}
        y={node.y + (node.kind === "veto" ? 3 : 5)}
        textAnchor="middle"
      >
        {score}
      </text>
      {node.kind !== "veto" && (
        <>
          <text
            className={`lvr-ref ${node.kind}${node.plateau ? " plateau" : ""}`}
            x={node.x}
            y={node.y - hh - 10}
            textAnchor="middle"
          >
            {node.id}
            {selected ? " ★" : ""}
          </text>
          {node.kind === "spine" && node.score != null && (
            <text
              className={`lvr-tag spine${node.plateau ? " plateau" : ""}`}
              x={node.x}
              y={node.y + hh + 18}
              textAnchor="middle"
            >
              {node.plateau ? "±0.00 · plateau" : "pass"}
            </text>
          )}
        </>
      )}
    </g>
  );
}

function LayerLabels({
  positioned,
  layerCount,
  meta,
  stageWidth,
}: {
  positioned: LineageNodePosition[];
  layerCount: number;
  meta: SimMetaPeriods;
  stageWidth: number;
}) {
  return (
    <svg
      className="lvr-labels"
      width={stageWidth}
      height={30}
      viewBox={`0 0 ${stageWidth} 30`}
      style={{ position: "absolute", left: 0, bottom: 0, pointerEvents: "none" }}
    >
      {Array.from({ length: layerCount }).map((_, i) => {
        const x = COL_X + i * COL_GAP;
        const isFlag = meta.flags.find((f) => f.layer === i);
        const isLive = positioned.some((n) => n.layer === i && n.kind === "run");
        const cls = isFlag ? "plateau" : isLive ? "live" : "";
        const text = i === 0
          ? "L0 · BASE"
          : isFlag
          ? `L${i} · ${isFlag.kind.toUpperCase()}`
          : isLive
          ? `L${i} · IN FLIGHT`
          : `L${i} · ${positioned.filter((n) => n.layer === i).length} ATTEMPTS`;
        return (
          <text
            key={`lbl-${i}`}
            className={`lvr-axis-label ${cls}`}
            x={x}
            y={20}
            textAnchor="middle"
          >
            {text}
          </text>
        );
      })}
    </svg>
  );
}
```

- [ ] **Step 2: Type-check**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

- [ ] **Step 3: Smoke**

```bash
cd escalon-web && npm run dev
```

Open `/runs/sim/loop`, drag the tree diagonally. Expected: viewport pans both axes simultaneously. Click a node when stationary → selects. Click after dragging → does NOT select. Wheel-scroll any direction → pans. Wait 2s, observe auto-scroll resumes for new layers (force a layer by editing sim-data, optional).

- [ ] **Step 4: Commit**

```bash
git add escalon-web/src/components/viewer/LineageTreeLive.tsx
git commit -m "feat(viewer): single-surface omnidirectional pan in LineageTreeLive"
```

---

## Task 12: Frontend — `cognition.css` pan-viewport rules + remove old scroll classes

**Files:**
- Modify: `escalon-web/src/design-system/cognition.css`

- [ ] **Step 1: Find and read the existing `.lvr-hscroll` and `.lvr-vscroll` blocks**

```bash
grep -nE "\.lvr-hscroll|\.lvr-vscroll" escalon-web/src/design-system/cognition.css
```

Note the line numbers (around 4623 and 4640). Read 20 lines starting at each.

- [ ] **Step 2: Delete the `.lvr-hscroll` block**

Open `escalon-web/src/design-system/cognition.css`. Find:

```css
.lvr-hscroll {
```

Delete that rule and any of its descendants (everything until the next sibling rule starts). Same for `.lvr-vscroll`.

- [ ] **Step 3: Append pan-viewport rules**

After the deleted region (or at the end of the lineage-tree block), add:

```css
/* Pan surface for LineageTreeLive — replaces nested h+v scroll containers. */
.lvr-pan-viewport {
  position: relative;
  overflow: hidden;
  height: 360px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 4px;
  touch-action: none;          /* prevent native scroll competing with pointer-drag */
  user-select: none;
}
.lvr-pan-stage {
  position: relative;
  will-change: transform;
}
```

- [ ] **Step 4: Type-check + smoke**

```bash
cd escalon-web && npx tsc --noEmit
cd escalon-web && npm run dev
```

Re-open `/runs/sim/loop`. The tree should now have a single bordered viewport, drag works in any direction.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/design-system/cognition.css
git commit -m "feat(css): pan-viewport rules; drop legacy lvr-hscroll/lvr-vscroll"
```

---

## Task 13: Frontend — Home `TreeBackdrop` y-restructure + `BestDeltaCounter`

**Files:**
- Modify: `escalon-web/src/routes/Home.tsx`

- [ ] **Step 1: Replace `TreeBackdrop` with monotonically-climbing coordinates and remove score text**

Open `escalon-web/src/routes/Home.tsx`. Replace the entire `TreeBackdrop` function (lines 10-58) with:

```tsx
function TreeBackdrop() {
  return (
    <svg
      className="tree-backdrop"
      viewBox="0 0 720 320"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      {/* Root (low) */}
      <circle className="tb-root" cx="20" cy="240" r="4" />

      {/* L1 — winner climbs to 200, losers floor at 260/295 */}
      <g className="tb-l1">
        <line className="tb-edge tb-edge-loser"  x1="20" y1="240" x2="180" y2="295" />
        <line className="tb-edge tb-edge-winner" x1="20" y1="240" x2="180" y2="200" />
        <line className="tb-edge tb-edge-loser"  x1="20" y1="240" x2="180" y2="260" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="295" r="3" />
        <circle className="tb-node tb-node-winner" cx="180" cy="200" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="260" r="3" />
      </g>

      {/* L2 — winner 160, losers 210/250 */}
      <g className="tb-l2">
        <line className="tb-edge tb-edge-loser"  x1="180" y1="200" x2="340" y2="250" />
        <line className="tb-edge tb-edge-loser"  x1="180" y1="200" x2="340" y2="210" />
        <line className="tb-edge tb-edge-winner" x1="180" y1="200" x2="340" y2="160" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="250" r="3" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="210" r="3" />
        <circle className="tb-node tb-node-winner" cx="340" cy="160" r="4.5" />
      </g>

      {/* L3 — winner 110, losers 170/210 */}
      <g className="tb-l3">
        <line className="tb-edge tb-edge-loser"  x1="340" y1="160" x2="500" y2="210" />
        <line className="tb-edge tb-edge-winner" x1="340" y1="160" x2="500" y2="110" />
        <line className="tb-edge tb-edge-loser"  x1="340" y1="160" x2="500" y2="170" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="210" r="3" />
        <circle className="tb-node tb-node-winner" cx="500" cy="110" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="170" r="3" />
      </g>

      {/* L4 — final winner climbs to 60, no losers (terminal) */}
      <g className="tb-l4">
        <line className="tb-edge tb-edge-winner" x1="500" y1="110" x2="660" y2="60" />
        <circle className="tb-node-final" cx="660" cy="60" r="6" />
        <circle className="tb-node-final-glow" cx="660" cy="60" r="11" />
      </g>
    </svg>
  );
}
```

(All `<text class="tb-score">` elements removed. Y-coords: root 240 → 200 → 160 → 110 → 60. Each loser floor lifts: 295/260 → 250/210 → 210/170. The "every new high higher than every previous high" and "every new low higher than every previous low" invariants both hold.)

- [ ] **Step 2: Add `BestDeltaCounter` component**

In `escalon-web/src/routes/Home.tsx`, after the `TreeBackdrop` function and before `STEPS`, add:

```tsx
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { AnimatedNumber } from "@/components/primitives";

function BestDeltaCounter() {
  const { data } = useQuery({
    queryKey: ["loops", "best-delta"],
    queryFn: () => api.listLoops({ limit: 100 }),
    staleTime: 30_000,
  });
  const bestDelta = data?.loops.reduce((m, l) => Math.max(m, l.delta), 0) ?? 0;
  const target = bestDelta > 0 ? bestDelta : 0.67;
  return (
    <span className="home-best-delta" aria-label={`current best delta ${target.toFixed(2)}`}>
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M5 1 L9 8 L1 8 Z" fill="var(--color-mint)" />
      </svg>
      <AnimatedNumber value={target} format={(n) => `+${n.toFixed(2)}`} duration={1200} />
    </span>
  );
}
```

(Move the existing `Link` import to keep imports grouped. The block at the top of the file should now contain: `Link`, `AppHeader`, `useQuery`, `api`, `AnimatedNumber`. Avoid duplicate imports.)

- [ ] **Step 3: Place `BestDeltaCounter` next to the title**

Find the existing:

```tsx
<h1 className="home-title">escalon</h1>
```

Replace with:

```tsx
<h1 className="home-title">
  escalon
  <BestDeltaCounter />
</h1>
```

- [ ] **Step 4: Add CSS for `.home-best-delta`**

Edit `escalon-web/src/design-system/cognition.css`. At the end of the file (or near other `.home-*` rules), append:

```css
.home-best-delta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: 14px;
  font-family: var(--font-mono);
  font-size: 14px;
  color: var(--color-mint);
  vertical-align: middle;
  font-weight: 500;
}
.home-best-delta svg {
  flex: 0 0 auto;
}
```

- [ ] **Step 5: Type-check + smoke**

```bash
cd escalon-web && npx tsc --noEmit
cd escalon-web && npm run dev
```

Open `http://localhost:5173/`. Expected: tree backdrop trends visibly upward (winner path climbs from bottom-left to top-right). No `0.55 / 0.61 / 0.68 / 0.72` numbers visible. To the right of "escalon", a green triangle + animated `+0.67` (or your real best Δ) shows.

- [ ] **Step 6: Commit**

```bash
git add escalon-web/src/routes/Home.tsx escalon-web/src/design-system/cognition.css
git commit -m "feat(home): monotonically-climbing tree + BestDeltaCounter"
```

---

## Task 14: Frontend — `RunViewer` resume/export controls + frozen loop_done branch

**Files:**
- Modify: `escalon-web/src/routes/RunViewer.tsx`

**Why:** Final wiring task. Past-runs viewer needs the same live trio in `loop_done` phase, plus resume + export buttons in the top bar, plus an ExportPanel slide-in.

- [ ] **Step 1: Add component-level state for export-panel toggle**

Replace the `RunViewer` default-export function body (lines 69-112) with:

```tsx
export default function RunViewer() {
  const params = useParams();
  const urlId = params.id ?? "";
  const run = useRun(urlId);
  const [exportOpen, setExportOpen] = useState(false);

  const events = useQuery({
    queryKey: ["loop-events", run.loop_id],
    queryFn: () => (run.loop_id ? api.listEvents(run.loop_id) : Promise.resolve({ events: [] as LoopEvent[] })),
    enabled: !!run.loop_id,
    refetchInterval: run.phase === "loop_running" ? 5_000 : false,
  });

  if (run.isLoading) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", urlId]} />
        <div className="real-page"><p className="muted">loading…</p></div>
      </main>
    );
  }

  if (run.error || !run.bakeoff) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", urlId]} />
        <div className="real-page"><p className="error">run not found</p></div>
      </main>
    );
  }

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", run.bakeoff.id]} />
      <div className="run-shell">
        <RunTopBar run={run} onResume={() => resumeMutation.mutate()} onToggleExport={() => setExportOpen((o) => !o)} resumeBusy={resumeMutation.isPending} />
        <div className="run-body">
          <RunMain run={run} events={events.data?.events ?? []} />
          <RunRail run={run} events={events.data?.events ?? []} exportOpen={exportOpen} onCloseExport={() => setExportOpen(false)} />
        </div>
      </div>
    </main>
  );
}
```

You'll have a TypeScript error on `resumeMutation` until step 2.

- [ ] **Step 2: Add `useResumeMutation` and update top bar**

At the top of `RunViewer.tsx`, ensure these imports exist (add as needed):

```tsx
import { useQueryClient } from "@tanstack/react-query";
```

Add a hook helper near the top of the file (above the `RunViewer` default export):

```tsx
function useResumeMutation(loopId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => loopId ? api.resume(loopId) : Promise.reject(new Error("no loop")),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["loops"] });
      if (loopId) {
        qc.invalidateQueries({ queryKey: ["loop-events", loopId] });
        qc.invalidateQueries({ queryKey: ["loop", loopId, "tree"] });
      }
    },
  });
}
```

Then inside `RunViewer`, instantiate after `useRun`:

```tsx
const resumeMutation = useResumeMutation(run.loop_id);
```

- [ ] **Step 3: Update `RunTopBar` to render resume + export when terminal**

Replace `RunTopBar` (lines 114-122) with:

```tsx
function RunTopBar({
  run,
  onResume,
  onToggleExport,
  resumeBusy,
}: {
  run: ReturnType<typeof useRun>;
  onResume: () => void;
  onToggleExport: () => void;
  resumeBusy: boolean;
}) {
  const isTerminal = run.phase === "loop_done";
  return (
    <header className="run-top-bar">
      <span className="status-pill">{run.phase === "loop_done" && run.loop?.halt_reason ? run.loop.halt_reason : run.phase}</span>
      <span className="run-id">{run.bakeoff_id}</span>
      {run.loop_id && <span className="muted">loop: {run.loop_id}</span>}
      {isTerminal && run.loop_id && (
        <span style={{ marginLeft: "auto", display: "inline-flex", gap: 8 }}>
          <button
            type="button"
            className="btn-ghost"
            onClick={onResume}
            disabled={resumeBusy}
            title="continue the loop from this lineage"
          >
            ↻ {resumeBusy ? "resuming…" : "resume"}
          </button>
          <button type="button" className="btn-ghost" onClick={onToggleExport}>
            ⬇ export
          </button>
        </span>
      )}
    </header>
  );
}
```

- [ ] **Step 4: Update `RunMain` — `loop_done` renders the same trio as `loop_running`, frozen**

Replace the `RunMain` function (lines 124-187) with:

```tsx
function RunMain({ run, events }: { run: ReturnType<typeof useRun>; events: LoopEvent[] }) {
  const [selected, setSelected] = useState<string | null>(null);

  // Suppress polling for terminal phase
  const isLive = run.phase === "loop_running";

  const lineageTree = useQuery({
    queryKey: ["loop", run.loop_id, "tree"],
    queryFn: () => api.getTree(run.loop_id!),
    enabled: !!run.loop_id && (run.phase === "loop_running" || run.phase === "loop_done"),
    refetchInterval: isLive ? 5_000 : false,
  });

  if (run.phase === "bakeoff_running") {
    return <Matrix bakeoffId={run.bakeoff_id} />;
  }
  if (run.phase === "bakeoff_done") {
    return <BakeoffDoneCanvas run={run} />;
  }
  if (run.phase === "loop_running" || run.phase === "loop_done") {
    return (
      <div className="loop-running-canvas">
        {run.loop_id && (
          <MetricsBoard
            loopId={run.loop_id}
            baselineScore={run.loop?.baseline_score}
            costCap={20}
            sparkline={run.loop?.score_by_layer ?? []}
          />
        )}
        <PipelineProgress events={events} halted={run.phase === "loop_done"} />
        {run.loop_id && (
          <LineageTreeLive
            nodes={lineageInputsFromTree(lineageTree.data)}
            meta={metaPeriodsFromEvents(events)}
            labels={lineageLabelsFromTree(lineageTree.data)}
            initialSelected={selected}
          />
        )}
      </div>
    );
  }
  return <HaltedCanvas />;
}
```

(`setSelected` becomes unused now that node selection lives inside `LineageTreeLive`. Remove it: change `const [selected, setSelected] = useState...` to `const [selected] = useState<string | null>(null);` or drop the line entirely if `selected` is also unused. If the variable was only used to populate `initialSelected`, keep it as `useState` — `setSelected` warning is acceptable but lint may complain. Cleanest: just do `const initialSelected: string | null = null;` and skip the state.)

- [ ] **Step 5: Update `RunRail` to mount `ExportPanel` slide-in**

Replace the `RunRail` function (lines 189-197) with:

```tsx
function RunRail({
  run,
  events,
  exportOpen,
  onCloseExport,
}: {
  run: ReturnType<typeof useRun>;
  events: LoopEvent[];
  exportOpen: boolean;
  onCloseExport: () => void;
}) {
  return (
    <aside className="run-rail">
      {exportOpen && run.loop_id && (
        <div className="run-rail-export-panel">
          <button
            type="button"
            className="run-rail-export-close"
            onClick={onCloseExport}
            aria-label="close export panel"
          >
            ×
          </button>
          <ExportPanel loopId={run.loop_id} />
        </div>
      )}
      <EventTicker events={events} />
      {run.loop_id && <RubricRail loopId={run.loop_id} events={events} />}
      {run.loop_id && <ResearchNotesRail events={events} />}
    </aside>
  );
}
```

- [ ] **Step 6: Add CSS for the export-panel slide-in**

Edit `escalon-web/src/design-system/cognition.css`. At the end, append:

```css
.run-rail-export-panel {
  position: relative;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: 4px;
  padding: 16px 18px 12px;
  margin-bottom: 14px;
}
.run-rail-export-close {
  position: absolute;
  top: 6px;
  right: 8px;
  background: transparent;
  border: none;
  color: var(--color-text-muted);
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
  padding: 2px 6px;
}
.run-rail-export-close:hover { color: var(--color-text-primary); }
```

- [ ] **Step 7: Remove `selected` and `nodeDetailQ` if dead-code (cleanup)**

In `RunMain`, the `nodeDetailQ` is no longer rendered (the old loop_done branch used it). Delete it:

```tsx
// DELETE these lines if they exist in your current file:
const nodeDetailQ = useQuery({
  queryKey: ["loop", run.loop_id, "node", selected],
  queryFn: () => api.getNode(run.loop_id!, selected!),
  enabled: !!run.loop_id && !!selected,
});
```

If kept, an unused import warning surfaces for `NodeDetailPanel`. Remove the `NodeDetailPanel` import if so. Same for `MetricsBanner`, `LineageTree` (the legacy lineage component) — they're no longer referenced.

Final cleanup imports (the top of the file should now only import what's used):

```tsx
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Matrix } from "@/components/viewer/Matrix";
import { RubricRail } from "@/components/viewer/RubricRail";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { MetricsBoard } from "@/components/viewer/MetricsBoard";
import { PipelineProgress } from "@/components/viewer/PipelineProgress";
import { LineageTreeLive } from "@/components/viewer/LineageTreeLive";
import { EventTicker } from "@/components/viewer/EventTicker";
import { ExportPanel } from "@/components/ExportPanel";
import { useRun } from "@/lib/run-entity";
import { api } from "@/lib/api";
import type { LoopEvent } from "@/lib/types";
import type { LineageInput } from "@/lib/lineage-layout";
import type { LineageNode } from "@/lib/types";
import type { SimMetaPeriods } from "@/lib/sim-data";
```

(`MetricsBanner`, `LineageTree`, `NodeDetailPanel` removed.)

- [ ] **Step 8: Type-check + smoke**

```bash
cd escalon-web && npx tsc --noEmit
```

Expected: clean.

```bash
cd escalon-web && npm run dev
```

Manual checks:

1. Navigate to `/runs` (RunsList) — pick a live run if any exist; otherwise `/runs/sim/loop`.
2. Navigate to `/runs/past` — pick a halted/error row.
3. Halted-row click should now open the viewer with frozen MetricsBoard + PipelineProgress + LineageTreeLive (terminal `return` cap visible on the rail).
4. Top bar shows `↻ resume` and `⬇ export` buttons. Click `⬇ export` — `ExportPanel` slides into the right rail above other rail components. Click `×` — panel closes.
5. Click `↻ resume` — `loop_resumed` event fires (event ticker) and the page becomes live (chips begin streaming again, no `return` cap).

- [ ] **Step 9: Commit**

```bash
git add escalon-web/src/routes/RunViewer.tsx escalon-web/src/design-system/cognition.css
git commit -m "feat(viewer): frozen loop_done view + resume/export top-bar controls"
```

---

## Final verification

- [ ] **All tests pass**

```bash
cd escalon-web && npx tsx --test src/lib/lineage-pan.spec.ts src/lib/run-entity.spec.ts src/components/viewer/PipelineProgress.spec.ts
```

Expected: 7 + 5 + 9 = 21 tests pass, 0 fail.

Also run any pre-existing tests:

```bash
cd escalon-web && npx tsx --test src/lib/lineage-layout.spec.ts src/components/wizard/TaskListInput.spec.ts
```

Expected: all pass.

- [ ] **Type-check the whole project**

```bash
cd escalon-web && npm run build
```

Expected: clean (`tsc --noEmit && vite build`).

- [ ] **Manual UX walkthrough**

Run `npm run dev` and verify each spec success criterion (§success-criteria of the design doc):

1. Click halted run from `RunsList` → frozen viewer opens.
2. Click halted run from `RunsHistory` → same.
3. Live run rail shows zero pending steps.
4. Halted run rail terminates with `return` chip.
5. Tree drag works diagonally; click selection works when stationary.
6. Home hero — winner path climbs monotonically; no inline scores; green-triangle counter to the right of "escalon".

- [ ] **Verify backend route works**

```bash
PYTHONPATH=src python -m uvicorn escalon.api.app:app --port 8000 &
sleep 2
LOOP_ID=$(curl -s http://localhost:8000/api/loops | python -c "import sys,json; r=json.load(sys.stdin); print(r['loops'][0]['id'] if r['loops'] else '')")
test -n "$LOOP_ID" && curl -s "http://localhost:8000/api/loops/$LOOP_ID" | python -m json.tool
kill %1 2>/dev/null
```

Expected: JSON response with `bakeoff_id` field present.

---

## Rollback plan

If any task lands and breaks the live run UX:

```bash
# Revert the most recent commit
git revert HEAD

# Or reset to the commit before this plan started (find via git log)
git log --oneline | grep "spec.*live loop fixes"
git reset --hard <hash-before-spec-commit>
```

The spec commit is the marker — anything after is plan execution. Since each task ends with its own commit, individual tasks can be reverted independently.

---

## Notes for the implementer

- Each task ends with a `git commit`. Don't batch commits across tasks.
- TypeScript strict mode is on; `npx tsc --noEmit` after every edit.
- `node:test` via `npx tsx --test` is the harness; not Vitest.
- The pre-existing `superpowers:test-driven-development` skill applies for the helper-extraction tasks (10, 4, 8). Use it.
- If a step's expected output diverges from what you observe, STOP and report — don't paper over.
- The CSS is one giant file. Append rather than insert mid-file unless explicitly instructed.
