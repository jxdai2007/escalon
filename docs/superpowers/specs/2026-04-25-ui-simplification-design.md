# UI simplification — fit the redone, fully-connected backend

**Date**: 2026-04-25
**Owner**: jxdai
**Status**: design approved · ready for implementation plan
**Scope**: single PR-sized refactor of `escalon-web` IA + components to match the bake-off → loop two-stage backend that landed through T1.4

---

## 1. Goals

- Cut the route count from 13 to 6.
- Collapse the two parallel wizards (legacy `Loop` + new `Bakeoff`) into one 4-step wizard.
- Fold the standalone `/sim`, `/strategies`, `/rubrics`, `/about`, `/start` pages into the surfaces where they belong (run viewer, home).
- Make the bake-off → optimization loop two-stage workflow the canonical journey, behind a single URL (`/runs/:id`).
- Strip the marketing-feeling hero off `/loops` (now `/runs`); promote it to the new home page (`/`).

## 2. Non-goals

- No backend redesign. Existing `/api/bakeoffs/*` and `/api/loops/*` endpoints stay. Two small additions are flagged in §11 — to be added if not present.
- No brand redesign. Tokens, type, ASCII halftone, sidebar mark stay.
- No light mode, mobile breakpoints (<768px), i18n, or WCAG AA audit. Deferred to existing `docs/ui-polish-plan.md`.
- No replacement of the React/Vite/RR6/TanStack Query/Zustand stack.
- No new feature work — every change is consolidation or removal.

## 3. Information architecture

Final route map (6 routes):

| URL | Page | Replaces |
|---|---|---|
| `/` | Home — hero + lede + single CTA + how-it-works + papers | `/about` |
| `/runs` | Live monitor list — running + paused, KPI strip, status filter | content of `/loops` (hero stripped, route renamed) |
| `/runs/past` | Past runs — accepted/halted/rejected | content of `/runs` (route renamed; old `/runs` route is replaced) |
| `/runs/new` | Unified 4-step wizard | `/loops/new` (legacy) + `/bakeoff/new` + `/start` |
| `/runs/:id` | Auto-advance viewer (3 phases) | `/loops/:id` + `/sim` + `/sim/:agentId` + `/bakeoff/:id` |
| `/agents` | Reference agent library (browse) | `/agents` |

Cut entirely: `/strategies`, `/rubrics`, `/start`, `/sim`, `/sim/:agentId`, `/about`, `/bakeoff/new`, `/bakeoff/:id`, `/loops/new` (legacy wizard). Old URLs receive 301 redirects (see §10).

The URL handle for `/runs/:id` is the **bake-off id** (`bakeoff_id`). The optimization loop's `loop_id` is fetched lazily once the user advances to phase 2.

## 4. Sidebar

| Slot | Content |
|---|---|
| Brand | `[ Escalon ]` mark + version line `v0.x · agent lab` |
| CTA | `+ new run` → `/runs/new` |
| Workspace nav | home · runs · history · agents (4 items) |
| Recent loops list | client-state-tracked recent run ids, fetched live (5s poll) |
| Footer | session clock, online dot |

Cut from current sidebar: `+ new loop` duplicate CTA, `run sim` CTA, `strategies`, `rubrics`, `about`, `start` nav items. Result: 4 nav items + 1 CTA (down from 8 + 2).

## 5. Per-page contract

### 5.1 `/` Home

- Header: brand + lede `architecture-aware meta-optimizer for LLM agents · drop in your agent · see specifically how it fails · run optimization strategies the system has reason to believe will help`.
- ASCII halftone field as background art (existing pattern, moved from `/loops`).
- Single primary CTA `▶ start new run` → `/runs/new` (no source preselection — wizard handles in step 1).
- "How it works" — 5-step list, copy carried verbatim from current `About.tsx` (introspect → baseline → diagnose → select → execute).
- "Papers" — 6-paper list carried verbatim from current `About.tsx` (DSPy, TextGrad, OPRO, PromptBreeder, JudgeFlow, Self-Consistency).
- Optional hero stat ("N runs · best Δ +X.XXX") fetched via `GET /api/loops?limit=1` — graceful hide on error.
- No sidebar interaction beyond brand. Single column, max-width 880px.

### 5.2 `/runs` Live monitor

- KPI strip at top (4 numbers + delta line) — carried from current `LoopList`.
- List of runs with `status ∈ {running, paused, proposing, ready}` — sortable by recent activity.
- Each row: status dot + name + delta + brief lineage chip.
- Filter chip group: `all live · running · paused · proposing`.
- Empty state: `nothing in flight. start a run →` with CTA.

### 5.3 `/runs/past`

- Same row template as `/runs`.
- Filter for `status ∈ {accepted, halted, rejected, complete, error}`.
- Default sort: most recent.
- Empty state: `no past runs yet. they show up here once finished or halted.`

### 5.4 `/runs/new` (wizard, 4 steps)

| Step | Job | Notes |
|---|---|---|
| 1. Input | Pick source (3 tabs) and provide it | tabs: `upload agent · paste tasks · describe in words`. each tab gates the next-button differently. paste = local parse. describe = `POST /api/intake/expand-tasks`, shows preview tasks streaming in. upload = `GET /api/reference-agents` for library + free-text path field. |
| 2. Rubric | Edit/confirm scoring criteria | rubric auto-suggested from input (or default). user can add/remove/reweight criteria. validation: at least 1 criterion. |
| 3. Calibrate | Mark anchor scores on sample tasks | preview tasks already fetched in step 1. user assigns anchor scores (e.g. "this output should be 0.8") to ≥ 2 tasks. soft warning if < 2; hard block if 0. |
| 4. Models + confirm | Pick bake-off matrix + cost preview + create | `GET /api/openrouter/models` for picker. multi-select N models. cost preview from `POST /api/loops/estimate-cost` (or per-bake-off equivalent — flag §11). final action: `POST /api/bakeoffs` → `bakeoff_id` → navigate `/runs/:bakeoff_id`. |

Step 1 source pre-selection via `?source=codebase|task_list|intent` query param (used by `/agents` "drop into wizard" link or future home CTAs).

### 5.5 `/runs/:id` Viewer (auto-advance, 3 phases + halted)

| Phase | Trigger | Layout |
|---|---|---|
| **Phase 1 running** | `bakeoff.status ∈ {running, proposing, ready}` | matrix canvas — cells progressively populate · top bar: status pill + `n/N cells done` + halt CTA · right rail: `RubricRail` + `ResearchNotesRail` (research notes from intent expander or selector) · no tree yet |
| **Phase 1 done** | `bakeoff.status = complete` AND `loop_id = null` | matrix shown · auto-suggested winner highlighted · CTA `start optimization with <model> · auto-picked from best aggregate Δ+X.XXX` · model picker dropdown to override · `POST /api/loops` → assigns `loop_id` |
| **Phase 2 running** | `loop.status ∈ {running, paused}` | bento canvas (carried from `RunSim`): agent strip + ghost previews + event stream · lineage tree fills in as variants spawn · phase 1 matrix collapses to a small chip in top bar (`baseline: <model> Δ+X.XXX`) · right rail: `RubricRail` + `ResearchNotesRail` + `NodeDetailPanel` (on selection) |
| **Phase 2 done** | `loop.status ∈ {complete, accepted}` | tree with winner highlighted · per-node detail on click · `accept · export` CTAs |
| **Halted** | `bakeoff.status = halted` OR `loop.status = halted` | last-phase canvas frozen · banner `halted at HH:MM:SS · resume` (if state allows) or `halted · view results` |

`PlateauModal` and `RubricDiff` are event-driven modals, fire during Phase 2 — unchanged behavior.

### 5.6 `/agents`

- Grid of reference agents (multi-agent coder, react-rag, generic-solo, humor-captioner, executor).
- Each card: name + archetype tag + brief description + "drop into wizard" link → `/runs/new?source=codebase&agent=<id>`.
- No CRUD — browse only.

## 6. Components

### 6.1 Routes (`escalon-web/src/routes/`)

| File | Action |
|---|---|
| `About.tsx` | rename `Home.tsx`, mount at `/`, add hero + single CTA |
| `LoopList.tsx` | rename `RunsList.tsx`, strip hero, KPI strip stays at top |
| `Runs.tsx` | rename `RunsHistory.tsx`, mount at `/runs/past`, status filter inverted |
| `Agents.tsx` | keep, add `?source=` link to wizard from each card |
| `LoopViewer.tsx` | rename `RunViewer.tsx`, fold in `RunSim` + `BakeoffViewer`, add 3-phase machine, mount at `/runs/:id` |
| `NewLoop.tsx` | rewrite as 4-step wizard (`StepInput · StepRubric · StepCalibrate · StepConfirm`), mount at `/runs/new` |
| `RunSim.tsx` | **cut** — bento + agent strip + ghost preview JSX migrates into `RunViewer` Phase 2 |
| `Strategies.tsx` | **cut** |
| `Rubrics.tsx` | **cut** |
| `BakeoffNew.tsx` | **cut** |
| `BakeoffViewer.tsx` | **cut** |
| `Start.tsx` | **cut** |

### 6.2 Wizard (`escalon-web/src/components/wizard/`)

14 step files → 4 step files + 4 sub-components.

| New file | Consolidates |
|---|---|
| `StepInput.tsx` | `Step0Picker`, `Step1Agent`, `Step1Describe`, `Step1TaskList`, `Step1IntentCompare`, `Step2Examples`, `Step2IntentTasks`, `TaskListInput` (now sub-component), `TaskReviewList` (moved from `bakeoff/`) |
| `StepRubric.tsx` | uses `RubricEditor` (sub-component, kept) |
| `StepCalibrate.tsx` | absorbs `Step3Calibrate`, uses `CalibrationTable` (sub-component, kept) |
| `StepConfirm.tsx` | absorbs `Step4Confirm` + `StepCompareModelsConfirm`, uses `ModelPicker` (sub-component, kept) |

Cut: `BakeoffWizard.tsx`. State: `wizard-state-compare.ts` merges into `wizard-state.ts` (single reducer).

### 6.3 Viewer (`escalon-web/src/components/viewer/`)

All keep, no rename — `RubricRail`, `ResearchNotesRail`, `PlateauModal`, `RubricDiff`, `CalibrationAnchorPopover`.

### 6.4 Bake-off (`escalon-web/src/components/bakeoff/`)

| File | Action |
|---|---|
| `BakeoffMatrix.tsx` | move to `viewer/Matrix.tsx`, used in Phase 1 + collapsed chip in Phase 2 |
| `BakeoffCellDetail.tsx` | move to `viewer/CellDetail.tsx` |
| `TaskReviewList.tsx` | move to `wizard/TaskReviewList.tsx`, sub-component of `StepInput` describe-tab |
| `BakeoffWizard.tsx` | **cut** |

Result: `components/bakeoff/` directory removed.

### 6.5 Shared

| Component | Action |
|---|---|
| `Sidebar.tsx` | trim to 4 nav items + 1 CTA per §4 |
| `CommandPalette.tsx` | prune entries pointing to cut routes |
| `AppHeader.tsx` | unchanged — crumbs reflect new IA naturally |
| `Toast.tsx` | unchanged |
| `CouncilHistogram.tsx` | unchanged |
| `NodeDetailPanel.tsx` | unchanged |
| `primitives.tsx` | unchanged |

### 6.6 New module

`escalon-web/src/lib/runs-phase.ts` — derives current viewer phase from `bakeoff.status` + `loop.status` (and `loop_id` presence). Pure function. Tested in §9.

```ts
type Phase = "bakeoff_running" | "bakeoff_done" | "loop_running" | "loop_done" | "halted";
function derivePhase(bakeoff: Bakeoff, loop: Loop | null): Phase
```

### 6.7 CSS

`design-system/cognition.css` (1612 lines) — prune dead rules for cut routes (`.run-sim-*`, `.bakeoff-*`, `.about-*`, `.start-*`, `.strategies-*`, `.rubrics-*`). Full file split deferred to `docs/ui-polish-plan.md`.

## 7. Data flow

### 7.1 The `Run` entity

The frontend wraps the two-stage backend behind one client-side type:

```ts
type Run = {
  bakeoff_id: string         // canonical URL handle
  loop_id: string | null     // null until phase 2 starts
  phase: Phase               // derived via runs-phase.ts
  bakeoff: Bakeoff           // /api/bakeoffs/:id
  loop: Loop | null          // /api/loops/:id once present
}
```

URL handle is `bakeoff_id`. The `loop_id` is fetched via `GET /api/loops?bakeoff_id=:bid` (assumes loops are queryable by `bakeoff_id` — see §11).

### 7.2 Endpoint mapping per page

| Page | Endpoints |
|---|---|
| `/` | optional `GET /api/loops?limit=1` for hero stat |
| `/runs` | `GET /api/loops?status=running,paused,proposing,ready` (5s poll) |
| `/runs/past` | `GET /api/loops?status=accepted,halted,rejected,complete,error` (30s poll) |
| `/runs/new` step 1 codebase | `GET /api/reference-agents` · on submit `POST /api/intake/infer` |
| `/runs/new` step 1 task_list | local parse (`parseTaskBlob`) only |
| `/runs/new` step 1 intent | `POST /api/intake/expand-tasks` |
| `/runs/new` step 4 | `GET /api/openrouter/models` · `POST /api/loops/estimate-cost` (or bake-off equivalent — see §11) · `POST /api/bakeoffs` |
| `/runs/:id` Phase 1 | `GET /api/bakeoffs/:bid` · `GET /api/bakeoffs/:bid/matrix` (2s poll until status=complete) · `GET /api/bakeoffs/:bid/cell?...` (on click) |
| `/runs/:id` Phase 1 → 2 transition | `POST /api/loops` with `{ bakeoff_id, executor_model, agent_id, rubric, tasks }` (see §11) |
| `/runs/:id` Phase 2 | `GET /api/loops/:lid/tree`, `/result`, `/blocks`, `/calibration-set`, `/rubric/versions`, `/proposals` · SSE `GET /api/loops/:lid/events` (5s poll fallback) |
| `/runs/:id` actions | `POST /api/loops/:lid/halt`, `/pause`, `/resume`, `/directive`, `/rubric/edit`, `/rubric/approve`, `/rubric/reject`, `/proposals/:pid/approve`, `/reject`, `POST /api/bakeoffs/:bid/halt` |
| `/agents` | `GET /api/reference-agents` |

### 7.3 Cross-cutting

- Polling via `@tanstack/react-query` `refetchInterval`. SSE primary, polling fallback when SSE drops.
- Error boundaries: per-page boundary that shows the error state from §8.
- Cancellation: navigating away aborts in-flight fetches.

## 8. States

Every route handles 5 states. Empty-state copy follows PRODUCT.md rule: warmth + concrete primary action + one-line context. Never `No items found.`.

| Page | Loading | Empty | Error | Partial |
|---|---|---|---|---|
| `/` | hero stat `…` | `0 runs · ready when you are` | hero stat hidden silently | n/a |
| `/runs` | 3 skeleton rows | `nothing in flight. start a run →` (CTA) | `couldn't reach api · retry` | `as of HH:MM:SS` stamp on cached data |
| `/runs/past` | skeleton | `no past runs yet. they show up here once finished or halted.` | same as `/runs` | n/a |
| `/runs/new` step 1 codebase | library skeleton | n/a | `library unavailable, paste agent code instead` | n/a |
| `/runs/new` step 1 task_list | n/a | `paste your tasks ↓` | inline parse errors per row | `n tasks · m accepted` count |
| `/runs/new` step 1 intent | preview tasks streaming in | `describe what your agent should do ↓` | `expansion failed: <reason> · retry` | partial preview shown as it streams |
| `/runs/new` step 2 | n/a | empty rubric blocks continue | inline per-criterion validation | n/a |
| `/runs/new` step 3 | n/a | n/a | n/a | soft warning if < 2 anchors; hard block if 0 |
| `/runs/new` step 4 | cost `…` | n/a | `create failed · <reason> · retry` toast, stay on step | n/a |
| `/runs/:id` Phase 1 | matrix skeleton | n/a | `bake-off not found` (404) | `n/N done · still warming up` after 60s no progress |
| `/runs/:id` Phase 1 done | n/a | every cell errored → `every cell errored · halt & restart` | partial errors → winner picked from completed cells, errored annotated | n/a |
| `/runs/:id` Phase 2 | tree skeleton | no variants yet → `proposer warming up` | SSE drop → `reconnecting · last event Xs ago` (falls back to poll) | `winner == baseline · no improvement found` callout when applicable |
| `/runs/:id` Halted | n/a | n/a | n/a | banner `halted at HH:MM:SS · resume / view results` |
| `/agents` | skeleton cards | seeded — shouldn't happen | `library unavailable · retry` | n/a |

`prefers-reduced-motion`: pulse / blink / toast-in / cell-flip animations disabled.

Toasts: top-right, 4s auto-dismiss for success, sticky for errors with explicit close.

## 9. Testing

### 9.1 Unit (Vitest)

| Target | Coverage |
|---|---|
| `wizard-state.ts` | source switch (codebase ↔ task_list ↔ intent) preserves cross-source fields where compatible · validation rejects empty rubric and < 2 anchors · payload builder produces correct `BakeoffCreateRequestV2` per source |
| `runs-phase.ts` | every status combo → expected phase · halted preserves last phase context · `loop_id = null` + `bakeoff.complete` → `bakeoff_done` |
| `parseTaskBlob` | existing tests carry over |
| `Sidebar.tsx` | renders 4 nav items + 1 CTA · no links to cut routes |
| `CommandPalette.tsx` | no entries to cut routes |
| Redirect table | every old URL listed in §10 redirects correctly with params preserved |

### 9.2 Component

| Component | Coverage |
|---|---|
| `StepInput` | three tabs render · pre-selected from `?source=` query · paste no-API · describe streams preview · upload library fallback |
| `StepConfirm` | cost estimate calls correct endpoint · `POST /api/bakeoffs` success → navigate · failure → toast + stay |
| `RunViewer` | each phase renders correct shell · phase machine driven by mocked status props · halted banner shown |
| `RubricRail`, `ResearchNotesRail`, `NodeDetailPanel`, `PlateauModal` | snapshot tests carry over |

### 9.3 E2E (manual checklist for v0; Playwright if installed)

1. Paste-tasks happy path: `/` → `/runs/new` → step 1 paste → 2 → 3 → 4 → create → `/runs/:bid` → matrix populates → winner picker → start loop → tree populates → done.
2. Describe path: same with describe tab; verify LLM expansion preview.
3. Upload-agent path: same with reference agent picked from library.
4. Halt + resume: halt mid-bake-off → halted state → resume → completes.
5. Old URL redirect: visit `/strategies` directly → land on `/runs` with toast.

### 9.4 Out of scope

WCAG audit, i18n, mobile (<768px) breakpoints (deferred to `docs/ui-polish-plan.md`).

## 10. Migration / sequencing

Implementation in this order to keep the app shippable at each commit:

1. **Add the new module** `lib/runs-phase.ts` + tests. No UI change. Mergable.
2. **Consolidate wizard reducer**: merge `wizard-state-compare.ts` into `wizard-state.ts`, update tests. New wizard files don't exist yet — bakeoff/loop wizards still functional.
3. **Build the 4-step wizard** as `routes/RunsNew.tsx` + `components/wizard/Step{Input,Rubric,Calibrate,Confirm}.tsx`. Mount at `/runs/new` alongside existing `/loops/new` and `/bakeoff/new`. Both paths work simultaneously.
4. **Build the new viewer** as `routes/RunViewer.tsx`. Mount at `/runs/:id` alongside existing routes. Confirm 3-phase machine works against live backend with one paste-tasks run.
5. **Build the new monitor** as `routes/RunsList.tsx` + `routes/RunsHistory.tsx`. Mount at `/runs` and `/runs/past`. Existing `/loops` still works.
6. **Build the new home** as `routes/Home.tsx`. Mount at `/`. Existing `/about` still works.
7. **Trim the sidebar** to the new 4-item shape. CommandPalette pruned in same commit.
8. **Add redirects** for all 10 cut/renamed routes per §3 table.
9. **Delete** the cut route files and their orphan components: `RunSim.tsx`, `Strategies.tsx`, `Rubrics.tsx`, `BakeoffNew.tsx`, `BakeoffViewer.tsx`, `Start.tsx`, `LoopList.tsx`, `LoopViewer.tsx` (after copying any remaining shared logic), `NewLoop.tsx` (legacy), `BakeoffWizard.tsx`. Move `bakeoff/` components to their new homes per §6.4.
10. **Prune CSS**: remove dead rules per §6.7. Run app through every route to confirm no visual regressions.
11. **Update docs**: `CLAUDE.md` and `README.md` route references; `docs/ui-polish-plan.md` per-route table updated to reflect new IA.

Each step ships independently. Steps 1-7 are additive (no removals). Step 8 starts redirecting old URLs. Step 9 deletes. Step 10 cleans CSS.

## 11. Open questions / backend assumptions

To verify before or during implementation. If any fail, add the small backend change in this scope.

1. **`POST /api/loops` accepts `bakeoff_id` field** and copies rubric/tasks from the bake-off, sets `executor_model` from request. Likely already true given recent unification commits — verify in `src/escalon/api/loops.py:164`. If missing, add field + copy logic (~20 LoC).
2. **`GET /api/loops?bakeoff_id=...` filter exists** so the viewer can find the linked loop after phase 2 starts. If missing, add query parameter (~5 LoC).
3. **Cost estimate endpoint coverage**: confirm `POST /api/loops/estimate-cost` works for bake-off shape (N models × M tasks), or whether a `POST /api/bakeoffs/estimate-cost` is needed. If needed, add (~10 LoC).
4. **Bake-off SSE events** — `runner.py` has an `on_progress` callback hook but no SSE wiring exposed. Polling (2s) is the fallback. Adding bake-off SSE (`GET /api/bakeoffs/:bid/events`) is optional polish — not blocking.
5. **Reference-agent → wizard linkage** — `?source=codebase&agent=:id` query param on `/runs/new` needs to pre-fill the wizard's StepInput codebase tab. Verify `parseTaskBlob` and `intake/infer` can take an `agent_id` shortcut, else require the user to upload code as today.

These are not blockers — implementation plan can verify-then-fix in the corresponding step.

## 12. Decisions made (record)

| # | Decision | Rationale |
|---|---|---|
| 1 | Moderate consolidation (6 routes) over Radical (4 routes) | Keep `/agents` browsable + URL-shareable past runs; only marginal nav cost. |
| 2 | Single CTA on home (`+ start new run`) over 3-CTA-per-source | Cleaner hero; wizard step 1 already has 3 tabs — pre-selection saves no clicks for first-time users. |
| 3 | 4-step wizard (one job per screen) over 3-step (dense) or 5-step (no consolidation) | Matches PRODUCT.md "show the work" — calibration deserves its own breathing room. |
| 4 | Auto-switch viewer (live → done) over user-controlled tabs or single canvas | Tabs pull rubric/strategies away from in-context viewing. Single canvas demands too much screen real estate. Auto-switch matches lab-instrument vibe. |
| 5 | One workflow URL `/runs/:id` over two-URL or auto-chain | Simplest user model: "I started a run, here it is, watch it advance through phases". Backend reality (two entities) hidden behind frontend `Run` wrapper. |
| 6 | Sidebar 4 items + 1 CTA over 8 items + 2 CTAs | Direct consequence of route map. |

---

**Next step**: implementation plan via `superpowers:writing-plans`.
