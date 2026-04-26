# Live Loop Fixes — Design

**Status**: approved, ready for implementation plan
**Date**: 2026-04-26
**Scope**: five frontend fixes to the live loop / run UX — past-runs viewer, infinite loop rail, omnidirectional tree pan, home hero animation refresh, and resume + export ergonomics on terminal runs

---

## Goal

Five live-loop UX issues are blocking effective demo + dogfooding:

1. **Past runs are unreachable.** Clicking a halted/complete run from `RunsList` or `RunsHistory` redirects to `/runs/past` and shows nothing. The viewer must render the same UI as a live loop, frozen, with resume + export controls.
2. **The pipeline rail is finite and pre-renders pending steps.** Today's `PipelineProgress` is a 9-step fixed grid with `pending` ghosts before activity. Runs are fundamentally loops — the rail must grow as the loop iterates and never show pending placeholders. Setup blocks once, then the iter cycle repeats until halt.
3. **The lineage tree only pans on one axis at a time.** Nested h-scroll outside, v-scroll inside. Diagonal drags fight the boundary. The tree must accept omnidirectional click-drag.
4. **The home hero animation is stale.** It zig-zags (root → up → down → up → down) and shows raw score numbers. It should trend monotonically upward and surface a real best-Δ counter, mirroring the live tree's identity.
5. **Resume + Export.** Halted runs need clear, visible controls to resume the engine and download the export bundle.

A parallel Claude is implementing the agentic research selector spec (`docs/superpowers/specs/2026-04-26-agentic-research-selector-design.md`). That work touches `lib/types.ts`, `ResearchNotesRail.tsx`, and the import surface of `RunViewer.tsx`. The conflict surface is small and explicitly documented in §10 below.

---

## Out of scope

- Backend changes to resume semantics for terminal-state loops. `POST /api/loops/{id}/resume` is wired but its effect on `halted` / `complete` loops is whatever the engine already does — no engine work in this spec.
- Mobile / narrow-viewport layout changes. Desktop only.
- Visual regression test scaffolding (Playwright). Manual verification + existing unit tests are the bar.
- Pinch-zoom on the tree. Drag-to-pan only.

---

## Architectural decisions

| # | Decision | Choice |
|---|---|---|
| Q1 | Past-run viewer treatment | Render the live trio (MetricsBoard + PipelineProgress + LineageTreeLive) frozen — no refetch, rail capped with `return` |
| Q2 | Past-run routing | `/runs/{loop_id}` and `/runs/{bakeoff_id}` both work. `useRun` tries bakeoff first, falls back to loop |
| Q3 | Resume / export placement | Two ghost buttons in `RunTopBar` (right-aligned). Export opens a slide-in drawer inside the right rail (not a modal) |
| Q4 | Rail composition | Setup [4]: introspect, baseline, rubric, score. Cycle [5] (repeats per iter): diagnose, select, execute, compare, score. Trailing `return` cap on halt |
| Q5 | Rail visual style | Preserve existing `.lvr-pipeline*` CSS unchanged. Stream extends horizontally, auto-scrolls right |
| Q6 | Pending state | Removed entirely. Markers exist only when an event for that step has fired |
| Q7 | Tree pan implementation | Single positioned surface. `pointerdown` → drag. 4px threshold disambiguates click-select from drag-pan |
| Q8 | Tree auto-scroll | Fires only if user hasn't dragged or wheeled in the last 2s. User input always wins |
| Q9 | Tree inertia | None. Clean stop on `pointerup` |
| Q10 | Home animation | Keep existing TreeBackdrop SVG; restructure Y so winners climb monotonically and losers' floor also climbs. Remove inline score text. Add a `BestDeltaCounter` next to the hero |
| Q11 | Best-Δ source | Max `delta` across all loops returned by `api.listLoops`. If no loops exist, fall back to `0.67` |
| Q12 | Coordination with agentic-selector spec | This spec owns `PipelineProgress.tsx`, `RunsList.tsx`, `RunsHistory.tsx`, `useRun`, `LineageTreeLive.tsx`, `Home.tsx`. The agentic spec owns `lib/types.ts` event-kind additions, `ResearchNotesRail.tsx` SelectorThoughtCard, and `RunViewer.tsx` lineage-helper imports. The only shared file (`RunViewer.tsx`) is touched in narrow, additive ways |

---

## Architecture

### Subsystem 1 — Past-runs viewer (Q1, Q2, Q3)

**The bug.** `RunsList.onRowClick` navigates to `/loops/${l.id}`. `App.tsx` redirects `/loops/:id` → `/runs/past`. Endless redirect — the viewer is unreachable. `RunsHistory` has the identical bug.

**The fix.**

1. Both `RunsList` and `RunsHistory` navigate to `/runs/{l.id}` (the loop id).
2. `App.tsx` removes the `/loops/:id` → `/runs/past` redirect (replaced by `/loops/:id` → `/runs/:id`).
3. `useRun(id)` is upgraded to accept either a bakeoff id or a loop id:
   - First try `api.getBakeoff(id)`. If 200, current behavior.
   - On 404 / typed `not_found` error, fall through to `api.getLoop(id)` (lookup the loop by id).
   - When the loop is found, derive `bakeoff_id` from the loop record (`loop.bakeoff_id`) and re-fetch the bakeoff for canonical display state.
   - If both lookups fail, render the existing "run not found" state.
4. The `Phase` derivation (`runs-phase.ts`) currently sends both `halted` and `error` loop states to phase `"halted"`, and `loop_done` is effectively unreachable (no `LoopStatus` value falls through). Fix: route `halted` and `error` loops to phase `"loop_done"` (with `halt_reason` carried through for the top-bar status pill). Phase `"halted"` is reserved for the bakeoff-halted-before-loop case (existing branch). The `HaltedCanvas` component goes unused; remove or repurpose it as a fallback for the bakeoff-halted case.

**The viewer.** When `phase === "loop_done"`, `RunMain` renders the SAME components as `loop_running` (`MetricsBoard`, `PipelineProgress`, `LineageTreeLive`) instead of the legacy `MetricsBanner` + `LineageTree` combo. Three differences:

- `useQuery({ refetchInterval: ... })` is set to `false` (no polling) when phase is `loop_done`.
- `LineageTreeLive` receives the same props but the auto-scroll-to-latest effects no-op when there's no new data (which there won't be — frozen).
- `PipelineProgress` reads the full event stream and renders all chips done plus the trailing `return` cap.

**Resume + Export controls.**

- `RunTopBar` gains a right-side action group (only when `phase === "loop_done"`):
  - `↻ resume` — calls `api.resume(loop_id)`, then invalidates the loop + events queries. On success the page becomes live.
  - `⬇ export` — toggles a state in `RunViewer` that mounts an `ExportPanel` inside `RunRail` above the existing rail components. Closes via an `×` button on the panel.
- Both buttons are styled as `.btn-ghost` (existing class). Resume gets a tooltip explaining what it does (`"continue the loop from this lineage"`).

**File-level changes.**

| File | Change |
|---|---|
| `escalon-web/src/routes/RunsList.tsx` | `onRowClick`: `/loops/${l.id}` → `/runs/${l.id}`. Remove `LIVE_STATUSES` filter so terminal loops appear too (or surface a separate "include past" toggle — see Q1 detail below). |
| `escalon-web/src/routes/RunsHistory.tsx` | `onClick`: `/loops/${l.id}` → `/runs/${l.id}`. |
| `escalon-web/src/App.tsx` | Replace the `<Route path="/loops/:id" element={<Navigate to="/runs/past" replace />} />` line with a small `<RedirectLoopToRun />` component (mirrors the existing `RedirectBakeoffToRun` pattern at lines 15-18) that pulls `:id` from `useParams` and renders `<Navigate to={\`/runs/${id ?? ""}\`} replace />`. `Navigate` doesn't substitute params automatically; this is the only correct shape. |
| `escalon-web/src/lib/run-entity.ts` | Extend `useRun` per the bakeoff-or-loop fallback above. |
| `escalon-web/src/lib/api.ts` | Add `getLoop(loopId)` if not present (returns `LoopListEntry`-shaped record by id). |
| `escalon-web/src/routes/RunViewer.tsx` | (a) `RunTopBar` adds resume + export buttons when phase is `loop_done`. (b) Replace the legacy `loop_done` branch's `MetricsBanner` + `LineageTree` + `NodeDetailPanel` combo with the same `MetricsBoard` + `PipelineProgress` + `LineageTreeLive` trio used by `loop_running`. (c) Pass `frozen: true` to `MetricsBoard`/`PipelineProgress` so internal `refetchInterval` is disabled. |

**RunsList filter behavior.** The current filter (`LIVE_STATUSES = ["running", "plateau"]`) hides terminal loops. Two compatible options:

- **A — keep RunsList live-only, surface past in RunsHistory.** Today's split. Past runs accessible via `/runs/past`. Click-through fixed by routing change.
- **B — single unified table.** Drop `LIVE_STATUSES` filter; let the existing status-chip filter do the work. `RunsHistory` becomes redundant — link from sidebar redirects to `/runs?status=halted`.

**Choice: A.** Less churn, preserves the existing IA. The blocker is just the dead-link click, which the routing fix solves.

### Subsystem 2 — Infinite loop rail (Q4, Q5, Q6)

**Why a redesign.** Today's `PipelineProgress`:

- Fixed 9-step grid (`PIPELINE_STEPS` from `escalon-data.ts`).
- Pre-renders all 9 chips with `pending` style before any event has fired.
- Maps each event kind to a step id; once seen, marks `done`.
- One step shows `running` (the first `pending` after `events.length > 0`).

This doesn't match the data: a real run iterates the cycle many times. Each iter re-runs diagnose / select / execute / compare / score. The current rail can't represent iter 2 at all.

**The new model.**

- A run produces an ordered list of `RailChip` records. Two layouts: a `setup` group (4 chips) and a sequence of `iter` groups (5 chips each). Plus a `return` cap when the loop terminates.
- `RailChip = { groupKey: "setup" | `iter:${n}` | "return", stepId: "introspect" | "baseline" | ... | "score" | "diagnose" | "select" | "execute" | "compare" | "return", state: "done" | "running" }`.
- The component computes the chip list from the event stream:

```ts
function chipsFromEvents(events: LoopEvent[]): RailChip[]
```

The mapping rules (event kind → chip emitted, with group):

| Event kind | Group | Step id | Notes |
|---|---|---|---|
| (initial render before any event) | `setup` | `introspect` | Implicit — server starts the run by running introspect first |
| `archetype_detected` (if emitted) | `setup` | `introspect` → done | Terminates introspect chip |
| `baseline_scored` | `setup` | `baseline` → done; `score` (setup) → done | Setup ends |
| `rubric_generated` (if emitted) | `setup` | `rubric` → done | Independent — may fire before or after baseline |
| `iteration_start` | new `iter:N` group; `diagnose` chip starts | iter cycle begins |
| `diagnosis_done` | `iter:N` | `diagnose` → done; `select` chip starts | |
| `strategy_picked`, `strategy_proposed` | `iter:N` | `select` → done; `execute` chip starts | |
| `variant_built`, `variant_build_failed`, `variant_scored` | `iter:N` | `execute` → done (after first `variant_scored`); `compare` starts | |
| `variant_accepted`, `variant_rejected` | `iter:N` | `compare` → done; `score` (per-iter) starts | |
| `layer_advanced` | `iter:N` | `score` → done; iter complete | |
| `loop_paused` / `loop_resumed` | (no chip — logged in EventTicker only) | | |
| (loop terminates: `halt_reason` non-null OR `run_complete` event in the future) | `return` | `return` → done | Cap |

Setup absorbs the first baseline-score implicitly: when `baseline_scored` arrives, both the `baseline` and the setup-group `score` chips go done together.

The chip list is monotone — chips only ever go from absent → running → done. No flicker.

**Visual style — unchanged.** All `.lvr-pipeline*` CSS in `cognition.css` is preserved as-is. The rail still renders 16px mint dots with a 22px accent dot for running, gradient track, and the active-callout below. Only the JSX structure changes:

- The single `lvr-pipeline-grid` becomes a flexbox stream with one `<div class="lvr-pipeline-step">` per chip.
- Iter group boundaries get a thin vertical divider (`<div class="lvr-pipeline-divider" />`) and a tag (`<span class="lvr-pipeline-iter-tag">iter N</span>`) above the dot row.
- The horizontal track-fill is computed from the proportion of done chips: `width: (doneCount / chipCount) * 100%`.
- The container scrolls horizontally; an effect auto-scrolls right when chip count grows.

**Files:**

| File | Change |
|---|---|
| `escalon-web/src/components/viewer/PipelineProgress.tsx` | Rewrite. New `chipsFromEvents` deriver, new flex-stream JSX. Same external props (`events: LoopEvent[]`). |
| `escalon-web/src/components/viewer/PipelineProgress.spec.ts` (new) | Unit tests for `chipsFromEvents`: empty events, mid-iter, iter boundary, halted, multi-iter |
| `escalon-web/src/design-system/cognition.css` | Append: `.lvr-pipeline-divider`, `.lvr-pipeline-iter-tag`, `.lvr-pipeline-stream { display:flex; overflow-x:auto; gap:0; }`. Remove `.lvr-pipeline-grid` rules (or keep as no-op — won't be referenced) |
| `escalon-web/src/lib/escalon-data.ts` | `PIPELINE_STEPS` becomes the canonical step-id metadata source (label + desc per step id), but the 9-element ORDERED list is now an unordered map. Refactor in place |

### Subsystem 3 — Omnidirectional tree pan (Q7, Q8, Q9)

**Today.** `LineageTreeLive` has nested scroll containers — `.lvr-hscroll` outside (horizontal scroll) and `.lvr-vscroll` inside (vertical). `useEffect` hooks call `scrollTo` to follow new content. User wheel/trackpad input is the only pan mechanism; click-and-drag does nothing.

**The fix — single positioned surface with manual drag.**

```
.lvr-tree-wrap                       (existing outer container)
  .lvr-pan-viewport                  (new — clip + ref for size)
    .lvr-pan-stage                   (new — translated by pan state)
      <MetaStateBar />               (existing — but now positioned absolutely inside the stage)
      <SVG chart>                    (existing)
      <LayerLabels />                (existing)
```

State:

```ts
const [pan, setPan] = useState({ x: 0, y: 0 });           // current translate
const dragStart = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
const lastUserInputAt = useRef(performance.now());
```

Pointer handlers on `.lvr-pan-viewport`:

- `onPointerDown(e)`: capture pointer; `dragStart.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y }`. Don't start dragging yet — wait for movement past threshold.
- `onPointerMove(e)`: if `dragStart` is null, ignore. Compute `dx = e.clientX - dragStart.x`, `dy = e.clientY - dragStart.y`. If `Math.hypot(dx, dy) > 4` and not yet dragging, begin dragging (set a flag, switch cursor to `grabbing`). Update `pan` to `{ x: clamp(dragStart.panX + dx, minX, 0), y: clamp(dragStart.panY + dy, minY, 0) }`. Update `lastUserInputAt`.
- `onPointerUp(e)`: release pointer capture. Reset `dragStart = null`. Reset cursor.
- `onWheel(e)`: also updates `lastUserInputAt`. Native wheel scroll is replaced by `setPan({ x: clamp(pan.x - e.deltaX, ...), y: clamp(pan.y - e.deltaY, ...) })`. `e.preventDefault()`.

Bounds:

```ts
const minX = -(stageWidth - viewportWidth);
const minY = -(stageHeight - viewportHeight);
// pan.x in [minX, 0], pan.y in [minY, 0]
```

Click-vs-drag: `<NodeBox>` `onClick` only fires if no drag was active. Track this with a ref `isDragging` set when the threshold is crossed. After `onPointerUp`, reset `isDragging` on the next tick (via `requestAnimationFrame`) so the synthetic `click` event sees the value.

Auto-scroll behavior:

```ts
useEffect(() => {
  if (performance.now() - lastUserInputAt.current < 2000) return;  // user is in control
  // animate pan toward target = { x: viewportOffsetX - latestLayerX, y: viewportOffsetY - spineTopY }
  setPan(target);
}, [latestLayerX, spineTopY]);
```

Single transition, no momentum, easing matches existing `cubic-bezier(0.22, 1, 0.36, 1)`.

No inertia, no momentum, no rubber-banding. Consistent with the live-loop-viewer aesthetic — physical metaphors are reserved for tree node interactions, not the workspace itself.

**Files:**

| File | Change |
|---|---|
| `escalon-web/src/components/viewer/LineageTreeLive.tsx` | Replace `.lvr-hscroll` + `.lvr-vscroll` containers with `.lvr-pan-viewport` + `.lvr-pan-stage`. Add pan state, pointer handlers, bounds calc. Auto-scroll effect now sets `pan` instead of calling `scrollTo` |
| `escalon-web/src/design-system/cognition.css` | Add `.lvr-pan-viewport { overflow:hidden; cursor:grab; ... }`, `.lvr-pan-stage { will-change: transform; transition: transform 380ms cubic-bezier(0.22, 1, 0.36, 1); }`. The transition is suppressed during drag via inline `style={{ transition: isDragging ? 'none' : undefined }}` |
| `escalon-web/src/components/viewer/LineageTreeLive.spec.ts` (new) | Unit tests for pan-clamp math (extracted as a pure helper) |

### Subsystem 4 — Home hero animation (Q10, Q11)

**Current state.** `TreeBackdrop` is a static SVG with 4 layers. Winners cy values: 100 → 190 → 100 → 160. Floor (loser cy values): 40 / 220, 40 / 120, 240 / 280, n/a. Trend zig-zags. Each winner has an inline score text (0.55, 0.61, 0.68, 0.72).

**Edits.**

1. **Y restructure.** Reposition winners and losers so:
   - Each new winner cy ≤ previous winner cy minus a small margin (climbs).
   - Each new loser cy is ≤ previous loser's worst cy (floor also climbs).
   - Final winner sits near the top (cy ≈ 60).
   - Concrete coords (matching the existing `viewBox="0 0 720 320"`):
     - Root `cy=240` (was 160)
     - L1 winner `cy=200` (was 100), losers `cy=260, cy=295`
     - L2 winner `cy=160` (was 190), losers `cy=210, cy=250`
     - L3 winner `cy=110` (was 100), losers `cy=170, cy=210`
     - L4 final `cy=60` (was 160)
   - Re-route every `<line class="tb-edge ...">` to terminate on the new node coordinates.
   - The visible up-down rhythm survives because the loser branches still fan out — but the envelope (max + min) climbs every layer.

2. **Remove inline score text.** Delete every `<text class="tb-score">` element from `TreeBackdrop`. The four `0.55 / 0.61 / 0.68 / 0.72` annotations go.

3. **`BestDeltaCounter` component.** New small component, inline in `Home.tsx`:

```tsx
function BestDeltaCounter() {
  const { data } = useQuery({
    queryKey: ["loops", "best-delta"],
    queryFn: () => api.listLoops({ limit: 100 }),
    staleTime: 30_000,
  });
  const bestDelta = data?.loops.reduce((m, l) => Math.max(m, l.delta), 0) ?? 0;
  const target = bestDelta > 0 ? bestDelta : 0.67;

  return (
    <span className="home-best-delta">
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M5 1 L9 8 L1 8 Z" fill="var(--color-mint)" />
      </svg>
      <AnimatedNumber value={target} format={(n) => `+${n.toFixed(2)}`} duration={1200} />
    </span>
  );
}
```

Render this after the `<h1 class="home-title">escalon</h1>` text — to the right of (or just below) the title — sized at ~14px so it reads as a subtle "live demo" badge:

```tsx
<h1 className="home-title">
  escalon
  <BestDeltaCounter />
</h1>
```

`AnimatedNumber` already exists in `@/components/primitives` and is used in `RunsList`. Default duration matches the existing 400-1200ms range. The count animates from 0 to target on first paint and any time `target` changes.

**Files:**

| File | Change |
|---|---|
| `escalon-web/src/routes/Home.tsx` | (a) Edit `TreeBackdrop` SVG — new Y coords, remove all `.tb-score` text. (b) Add `BestDeltaCounter` component. (c) Insert it inside `<h1 class="home-title">`. |
| `escalon-web/src/index.css` *or* `cognition.css` | Add `.home-best-delta { display:inline-flex; align-items:center; gap:6px; margin-left:14px; font:14px ui-monospace, "JetBrains Mono", monospace; color:var(--color-mint); vertical-align:middle; }` |

### Subsystem 5 — Coordination with agentic-research-selector

The two specs ship roughly in parallel. Conflict matrix:

| File | This spec | Agentic-selector spec | Conflict |
|---|---|---|---|
| `lib/types.ts` | (none) | adds `selector_thought`, `step_budget_exceeded` to `EventKind`, adds `SelectorThoughtPayload` | None — agentic owns it |
| `routes/RunViewer.tsx` | (a) `RunTopBar` resume + export buttons. (b) Replace `loop_done` branch components. (c) Pass `frozen` flag to viewer components. | (none — they finished swapping `loop_running` in Task 16) | Same file, different regions. Manual merge trivial — they touch lines ~140-170 (loop_running branch); we touch lines ~115-125 (top bar) and ~170-187 (loop_done branch) |
| `routes/RunsList.tsx`, `routes/RunsHistory.tsx` | Routing fix | (none) | None |
| `lib/run-entity.ts` | Bakeoff-or-loop fallback in `useRun` | (none) | None |
| `lib/api.ts` | `getLoop(loopId)` if missing | (none) | None |
| `components/viewer/PipelineProgress.tsx` | Rewrite | (consumes events including new `discovery_*` and `strategy_proposed` — but those are already in `KIND_TO_STEP`) | None directly — but: the rewrite must keep mapping `discovery_*` and `strategy_proposed` events to the `select` step in the active iter group, so the agentic-selector's tool-call events still update the rail |
| `components/viewer/LineageTreeLive.tsx` | Pan refactor | (none) | None |
| `components/viewer/ResearchNotesRail.tsx` | (none) | adds `SelectorThoughtCard` | None |
| `routes/Home.tsx` | TreeBackdrop edits + `BestDeltaCounter` | (none) | None |
| `design-system/cognition.css` | Append pan + iter-tag + best-delta classes | (none) | None |

**Mitigations:**

1. Implementation order: this spec's tasks land first (smaller surface). Agentic spec can rebase trivially.
2. Where both specs touch `RunViewer.tsx`, keep the imports list as a single import block alphabetized so merge tools resolve clean. Note in the implementation plan: "if rebasing on agentic-selector, the RunViewer import block may already include some symbols you're adding".
3. `PipelineProgress` rewrite explicitly preserves the event-kind → step-id mapping for all kinds the agentic spec relies on. Document the mapping in the rewrite to make this verifiable.

---

## Data flow

### Past-runs viewer

```
RunsList row click
  → navigate("/runs/" + loop_id)
  → RunViewer mounts with id = loop_id
  → useRun(id):
       try api.getBakeoff(id) → 404
       → api.getLoop(id) → loop record (includes bakeoff_id)
       → api.getBakeoff(loop.bakeoff_id) → bakeoff record
       → derivePhase(bakeoff, loop) → "loop_done"
  → RunMain renders MetricsBoard + PipelineProgress + LineageTreeLive
       polling disabled because phase is loop_done
  → RunTopBar renders [↻ resume] [⬇ export] when phase is loop_done
```

### New rail

```
events from useQuery({queryKey: ["loop-events", loop_id]})
  → chipsFromEvents(events) → RailChip[]
  → group by groupKey
  → render flex stream:
       [setup divider] [chip] [chip] [chip] [chip]
       [iter 1 divider] [chip × 5]
       [iter 2 divider] [chip × 5 — last in flight]
       (no return cap until halt)
  → on layoutEffect: scroll container to right edge
```

### Tree pan

```
pointerdown → save start coords + current pan
pointermove → if movement > 4px → enter drag
              → setPan({ x: clamp(...), y: clamp(...) })
              → mark lastUserInputAt = now()
pointerup → release; reset isDragging on next rAF
wheel → preventDefault → setPan(...) → mark lastUserInputAt
auto-scroll effect → if (now - lastUserInputAt > 2000) → setPan(target) with transition
```

---

## Error handling

| Surface | Failure mode | Treatment |
|---|---|---|
| `useRun` bakeoff lookup | 404 | Try loop fallback |
| `useRun` loop fallback | 404 | Show "run not found" (existing branch) |
| `api.resume(loop_id)` | 4xx / 5xx | Toast error via existing `Toast` component. Leave page state unchanged |
| Export download | network error | `ExportPanel` already handles its own error UI |
| Pan: `setPointerCapture` not supported (older browsers) | n/a | Modern targets only — Chrome/Edge/Safari/Firefox all support since 2017 |
| Tree pan: stage smaller than viewport | bounds clamp would invert | Special-case: if `stageWidth < viewportWidth`, clamp pan.x to 0 (no horizontal pan needed). Same for vertical |
| Rail: events arrive out of order | (sequence_id is monotonic) | Sort by `sequence_id` before deriving chips |
| `BestDeltaCounter` query fails | network / no loops | Fall back to `0.67` target — feature still renders |

---

## Testing

### Unit tests

| Test file | Coverage |
|---|---|
| `escalon-web/src/components/viewer/PipelineProgress.spec.ts` (new) | `chipsFromEvents`: empty input, only setup events, mid-iter execution, iter boundary (`layer_advanced` → next iter starts on `iteration_start`), halted run gets `return` cap, sequence_id reordering, agentic-selector events (`discovery_started`, `strategy_proposed`) map to `select` step in active iter |
| `escalon-web/src/lib/lineage-pan.spec.ts` (new — extract pan-clamp math from `LineageTreeLive`) | Bounds clamping when stage > viewport, when stage < viewport (no pan), when stage == viewport, drag start with non-zero current pan |
| `escalon-web/src/lib/run-entity.spec.ts` (new) | `useRun` returns loop_done phase when given a loop id of a halted loop, returns "not found" when both lookups fail |

### Manual verification

1. Click a halted run from `RunsList` → opens viewer with frozen rail, all-green chips, terminal `return` cap.
2. Click a halted run from `RunsHistory` → same behavior.
3. Click `↻ resume` on a halted run → loop status flips back to `running`, chips begin flowing live, `return` cap disappears, polling re-enables.
4. Click `⬇ export` → `ExportPanel` slides into right rail. Click `×` → panel removes.
5. On a live run, drag the tree diagonally — viewport pans both axes, no axis lock.
6. On a live run, do nothing for 2s after a new layer arrives — viewport auto-scrolls to follow.
7. Click a node mid-pan — selection works (drag threshold prevents misfire). Click a node when stationary — selection works.
8. Home page hero — tree backdrop trends visibly upward (every winner higher than previous), no inline score numbers visible, green-triangle counter to the right of "escalon" animates from 0 to current best Δ (or 0.67 if none).

---

## Telemetry

No new telemetry. The agentic-selector spec already covers selector-side events. Frontend interactions (button clicks, pan distances) are not instrumented in this spec.

---

## Risks

1. **Rebase friction with agentic-selector spec on `RunViewer.tsx`.** Mitigation: this spec lands first; agentic rebases. The two regions are non-adjacent.
2. **`useRun` fallback path not hit in dev.** If the bakeoff lookup never returns 404 (e.g., the bakeoff table is permissive), the loop fallback won't activate. Mitigation: explicitly handle the case `bakeoff.status === "complete"` AND `id != bakeoff.id` AND `loop_id` matches `id` — i.e., the URL param is a loop id, not a bakeoff id. Tests cover both paths.
3. **Pan transition flicker.** When the auto-scroll effect fires while a transition is in flight, the destination jumps. Mitigation: only fire auto-scroll when `transitionend` has fired (track a ref).
4. **`AnimatedNumber` query loop.** `BestDeltaCounter` polls `listLoops` every 30s; if the user keeps the home page open, this stays cheap (existing endpoint). No additional risk.
5. **Pending state removal regresses error rendering.** Today, pending steps signal "expected but not yet seen". Removing them means a stuck run looks like nothing's happening. Mitigation: rail still shows the active-callout card highlighting the running step; if no step is running and no halt event has fired, the active card surfaces a `idle / awaiting next iter` line.

---

## Success criteria

1. Clicking a row in `RunsList` for a `halted` or `error` loop opens the viewer with the live trio frozen — no console errors, no redirect loop.
2. Clicking a row in `RunsHistory` does the same.
3. The pipeline rail on a live run shows zero pending steps. As events arrive, chips appear left-to-right, mark done in mint, and the running chip animates accent. Iter boundaries are visually demarcated.
4. On a halted run, the rail terminates with a `return` chip pinned to the right of the visible content.
5. On a live run, dragging the lineage tree diagonally pans both axes simultaneously. Click-to-select still works.
6. The home hero `<TreeBackdrop>` shows a monotonically-climbing winner path. No inline `0.55 / 0.61 / ...` text. A green-triangle Δ counter animates next to "escalon", showing the current best Δ from the user's loops (or `+0.67` fallback).
7. `npm test` passes including the three new spec files.
8. `npx tsc --noEmit` clean.
9. The agentic-research-selector spec (parallel work) merges into this branch with conflicts only in the `RunViewer.tsx` import block, and that conflict resolves in <60 seconds of manual editing.

---

## Follow-up plans

1. **Backend resume semantics for terminal loops.** `POST /api/loops/{id}/resume` is currently scoped to "resume from pause". Extending it to restart a `halted` loop with the existing lineage as starting state requires engine work (separate spec).
2. **Mobile / touch gestures on the tree.** Today's pan handles `pointer*` events but the threshold and momentum tuning needs touch-specific testing (separate spec).
3. **Pinch-zoom on the tree.** Out of scope here — useful for very deep loops (separate spec).
4. **`RunsHistory` redesign.** Today it's a stripped table. Once unified routing exists, decide whether to merge with `RunsList` (separate spec).
5. **Visual regression tests.** Playwright + Percy or similar (separate spec).
