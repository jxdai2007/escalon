# AdaRubric Prefill — Setup Wizard Step 1 → 2 Transition

**Status:** Approved (brainstorm)
**Date:** 2026-04-25
**Owner:** /runs/new wizard
**Touches:** `escalon-web/src/{routes,components/wizard,lib}/*`, `src/escalon/{intake,api}/*`

---

## 1. Problem

`/runs/new` (the unified 4-step wizard at `escalon-web/src/routes/RunsNew.tsx`) currently shows an **empty rubric** (step 2) and **empty calibration table** (step 3) for every new run. `initialUnifiedWizardState` seeds `rubric: { criteria: [] }` and `calibration: []`, and no infer call is fired between steps. The old `Start.tsx` wizard wired up `POST /api/intake/infer` via `INFER_START / INFER_SUCCESS`, but that wiring was not carried into the unified wizard.

This is wrong on two axes:

1. **Demo failure mode.** Empty fields look like an unfinished product. AdaRubric (paper `papers/2603.21362_adarubric.pdf`) is a core differentiator — task-adaptive rubrics generated per task, with N=5 dimensions × 5 verbalised levels each. Showing `[{name: "quality", weight: 1.0}]` (the current `DEFAULT_RUBRIC` in `TaskListInput.parser.ts`) is the static-rubric anti-pattern the paper explicitly criticises.
2. **PRODUCT principle violation.** Principle 1 ("show the work") and Principle 5 ("trust through traceability") both require the user to see *why* each criterion was chosen. Empty fields hide the system's reasoning entirely.

## 2. Goal

After the user finishes step 1 of `/runs/new` and clicks `next →`:

1. Show a loading rail (3-stage pipeline animation) while the backend derives a task-adaptive rubric + calibration anchors via AdaRubric-style LLM inference.
2. On success, auto-advance to step 2 with the rubric **prefilled with 5 dimensions × 5 levels each**, plus step 3 calibration table prefilled with 3 anchored rows.
3. Show a provenance banner so the user knows fields are AI-generated and may edit them.
4. On failure, present a `retry` / `continue with default` choice — never block the demo.

This is **input-source-aware**: works for `task_list`, `describe`, and `codebase` source modes.

## 3. Decisions (locked during brainstorm)

| # | Decision | Rationale |
|---|---|---|
| Q1 | Autofill all 3 sources (task_list, describe, codebase) | Don't ship a half-feature. |
| Q2 | For `task_list`: server summarises structured tasks → synthetic task description → AdaRubric prompt (one round-trip). | Paper-aligned (rubric per task family, cached). Avoids per-task N×LLM cost (option C) and bland concat (option A). |
| Q3 | Loading UI: stage-by-stage rail (parse · synthesise · score), reusing LiveCanvas vocab. | Matches existing motion vocab; "show the work" without being noisy. |
| Q4 | Failure: dual button — `retry` (re-fires infer) + `continue with default` (uses `[{quality:1.0}]` fallback with banner). | Never blocks the demo path. |
| Q5 | Extend `RubricCriterion` schema with `levels: RubricLevel[]` (5 levels per criterion, faithful to paper). RubricEditor + CalibrationTable updated. | Levels are the AdaRubric differentiator — losing them defeats the purpose. |
| Q6 | Calibration: 3 rows from user's first 3 task inputs; LLM generates `ideal_output` + scores per criterion. | Real user input → grounded demo. |
| Q7 | Codebase source: `intent_expander.py` (existing in `src/escalon/bakeoff/intent_expander.py`) → synthetic task description → AdaRubric prompt. | Reuses existing logic; two LLM hops acceptable for a one-shot setup step. |
| Q8 | Disclosure: banner at top of step 2 — "auto-filled from your tasks · 5 dimensions, weights normalized · `[see how]`". `[see how]` opens a popover with task_family + family_rationale + per-criterion rationales. Banner morphs to "edited from auto-fill · `[see original]`" on first edit. | Trust-through-traceability without per-row chip clutter. |

## 4. Behaviour

### 4.1 Trigger

The infer call fires when:
- User is on step 1 of the unified wizard
- `validateUnifiedStep(state, 1)` returns `{ ok: true }`
- User clicks `next →`

The reducer dispatches `INFER_START`, `RunsNew.tsx` `useEffect` calls `inferRubric(...)`, on resolve/reject dispatches `INFER_SUCCESS` (auto-advances `step` to 2) or `INFER_FAILURE`.

### 4.2 Loading rail

While `state.inferring === true` and `state.step === 2`, render `<InferLoadingRail/>` in place of `<StepRubric/>`:

```
[●parse]──[ synthesise ]──[  score-anchor  ]
 reading 6 tasks…
```

Three nodes, horizontal. Active node pulses (motion vocab: 1.0–1.6s `ease-out infinite`). Done node renders ✓ in mint. Status text below the active node.

Stage progression is **time-driven on the client** (cosmetic) — backend returns one response. Stages: `parse` (200ms) → `synthesise` (~LLM latency ÷ 2) → `score-anchor` (~LLM latency ÷ 2 + 200ms). On `INFER_SUCCESS` all stages flip to ✓ then rail dismisses with 300ms fade.

### 4.3 Failure

On `INFER_FAILURE`:
- Failed node turns red, ⚠ glyph, error text below ("LLM timeout · 12s", "rubric schema invalid", etc.)
- Two buttons appear under the rail: `[ retry ]` (`btn-secondary`) and `[ continue with default ]` (`btn-ghost`)
- `retry` → dispatch `RETRY_INFER` (re-fires same infer call)
- `continue with default` → dispatch `USE_DEFAULT_RUBRIC` → seeds `rubric.criteria = [{name:"quality", weight:1.0, levels:[5 default-tier levels]}]`, `calibration = []`, sets `inferError = null`, `inferProvenance = null`, advances to step 2 with banner "auto-fill failed — using default · `[retry]`".

### 4.4 Step 2 (StepRubric) prefilled

- Banner at top of card: `auto-filled from your tasks · 5 dimensions, weights normalized · [see how]`
- `[see how]` opens popover (anchored, click-outside-to-close) with:
  - **Task family**: `code-debugging` (from `state.inferProvenance.task_family`)
  - **Why these dimensions**: `family_rationale` (1-2 sentences)
  - **Per-criterion**: list of `criterion.name → criterion.rationale`
- RubricEditor shows N criteria; each row has the existing fields (name, description, weight) **plus** a collapsible `[▸ levels]` toggle revealing 5-row level editor (`score, label, example`)
- Banner state machine:
  - `inferring=false, inferProvenance!=null, inferEdited=false` → "auto-filled from your tasks · …"
  - First edit (any `SET_RUBRIC_CRITERIA` or `SET_CALIBRATION` after success) → `MARK_INFER_EDITED` → banner morphs to "edited from auto-fill · `[see original]`"
  - `inferError != null` (after `USE_DEFAULT_RUBRIC`) → "auto-fill failed — using default · `[retry]`"

### 4.5 Step 3 (StepCalibrate) prefilled

- Same banner pattern (shared component reads same state).
- 3 rows already populated from `state.calibration`. Each `score` cell shows the matching `RubricLevel.label` on hover (tooltip).
- User can edit any cell; first edit sets `inferEdited=true`.

## 5. Schema changes

### 5.1 `escalon-web/src/lib/types.ts`

```ts
export interface RubricLevel {
  score: 1 | 2 | 3 | 4 | 5;
  label: string;       // e.g. "broken" → "exemplary"
  example: string;     // concrete behaviour describing this level
}

// Extended:
export interface RubricCriterion {
  name: string;
  description: string;
  weight: number;
  levels: RubricLevel[];        // NEW — exactly 5, sorted asc by score
  rationale?: string;           // NEW — provenance for [see how] popover
}

export interface InferRubricRequest {
  source: "task_list" | "describe" | "codebase";
  description?: string;
  values_text?: string;
  tasks?: BakeoffTaskInput[];
  repo_url?: string;
  repo_path?: string;
}

export interface InferRubricResponse {
  task_family: string;                       // e.g. "code-debugging"
  rubric: { criteria: RubricCriterion[] };
  calibration: UnifiedCalibrationRow[];      // exactly 3
  provenance: {
    synthesised_task_description: string;
    family_rationale: string;
  };
  warnings: string[];
}
```

### 5.2 `UnifiedWizardState` (`escalon-web/src/components/wizard/wizard-state.ts`)

Add fields:

```ts
inferring: boolean;
inferError: string | null;
inferProvenance: { task_family: string; family_rationale: string } | null;
inferEdited: boolean;
```

Default values: all `false` / `null`.

### 5.3 New actions

```ts
| { type: "INFER_START" }
| { type: "INFER_SUCCESS"; payload: InferRubricResponse }
| { type: "INFER_FAILURE"; error: string }
| { type: "RETRY_INFER" }                  // identical to INFER_START semantics
| { type: "USE_DEFAULT_RUBRIC" }           // seed default + clear inferError + advance
| { type: "MARK_INFER_EDITED" }
```

### 5.4 Reducer rules

- `INFER_START` / `RETRY_INFER`: `inferring=true, inferError=null`
- `INFER_SUCCESS`:
  - `inferring=false`
  - `rubric.criteria = payload.rubric.criteria` (with rationale attached per-criterion if provided)
  - `calibration = payload.calibration`
  - `inferProvenance = { task_family, family_rationale }`
  - `inferEdited = false`
  - `step = 2`
- `INFER_FAILURE`: `inferring=false, inferError=error`
- `USE_DEFAULT_RUBRIC`: seeds `rubric.criteria = [DEFAULT_QUALITY_CRITERION_WITH_LEVELS]`, `calibration = []`, **keeps** `inferError` populated (banner reads it to show the "auto-fill failed — using default" state), sets `inferring = false`, `inferProvenance = null`, `step = 2`. The `[retry]` action in this banner dispatches `RETRY_INFER` which clears `inferError` and re-enters the loading rail.
- `SET_RUBRIC_CRITERIA` and `SET_CALIBRATION`: if `inferProvenance != null && inferEdited === false`, set `inferEdited = true` as a side effect.

### 5.5 `DEFAULT_QUALITY_CRITERION_WITH_LEVELS`

```ts
const DEFAULT_QUALITY_CRITERION_WITH_LEVELS: RubricCriterion = {
  name: "quality",
  description: "overall output quality",
  weight: 1.0,
  levels: [
    { score: 1, label: "broken",     example: "output is empty, irrelevant, or fails the task entirely" },
    { score: 2, label: "weak",       example: "addresses the task but with major flaws or omissions" },
    { score: 3, label: "acceptable", example: "meets the basic requirement; serviceable but unremarkable" },
    { score: 4, label: "strong",     example: "addresses the task well with minor room to improve" },
    { score: 5, label: "exemplary",  example: "outstanding, complete, no obvious flaws" },
  ],
};
```

The same 5-level fallback is used by `TaskListInput.parser.ts`'s existing `DEFAULT_RUBRIC` constant (replace it).

### 5.6 Backwards compat

- Keep old `IntakeInferResponse`, `IntakeRubricCriterion`, `IntakeCalibrationSeed`, `IntakeInferRequest` types intact (Start.tsx wizard still uses them).
- `RubricCriterion.levels` introduced as **non-optional** in the type, but a one-time migration pass adds `levels: [DEFAULT_5_LEVELS]` to any existing constants in repo (RubricEditor consumers, RubricRail, RubricDiff, fixture data). No DB migration required — `RubricCriterion` is not persisted by the wizard until the bake-off is created, and bake-off backend already accepts arbitrary criterion JSON.
- Viewer-side consumers (`RubricRail.tsx`, `RubricDiff.tsx`) treat `levels` as optional via `?? []` for safety.

## 6. Backend

### 6.1 New endpoint

`POST /api/intake/infer-rubric-v2` in `src/escalon/api/intake.py`. Pydantic models mirror `InferRubricRequest` / `InferRubricResponse` from §5.1.

### 6.2 Logic in `src/escalon/intake/spec_inference.py`

Add `infer_rubric_v2(req: InferRubricRequest) -> InferRubricResponse`:

1. **Derive synthetic task description** based on `source`:
   - `describe`: use `description + values_text` directly.
   - `task_list`: prompt LLM with `tasks[]` (titles + inputs + task_types) → "summarise into 1-paragraph task description that captures what this set of tasks tests". Cache on `hash(sorted(task inputs))`.
   - `codebase`: invoke the existing `intent_expander` logic (`src/escalon/bakeoff/intent_expander.py`) on `repo_url`/`repo_path` to derive a task description. Implementation picks the appropriate entry point in that module.
2. **AdaRubric prompt** (single LLM call) — generate N=5 `RubricCriterion` with full `levels[]` and `rationale`. Use structured output (JSON schema) per paper §3.2. Validate; one retry on parse failure.
3. **Task family classification** — same LLM response includes `task_family: string` (e.g. "code-debugging", "creative-writing"). If parse fails, set `task_family = "general"`.
4. **Calibration generation** — second LLM call with the rubric and the first 3 task inputs (or 3 LLM-synthesised representative inputs for `describe`/`codebase`). Returns 3 `(input, ideal_output, scores: Record<criterion_name, 1..5>)`.
5. Combine into `InferRubricResponse`. Return.

### 6.3 Caching

In-memory only for v1: `lru_cache` keyed on `hash(synthesised_task_description)` for the rubric step. Calibration is not cached (depends on per-task input). Persistent cache (escalon.db) deferred to a follow-up.

### 6.4 Error contract

- Network/LLM timeout (>20s) → 504, frontend shows `INFER_FAILURE` with "LLM timeout".
- JSON parse failure after 1 retry → 502 with `{ error: "rubric schema invalid", warnings: [...] }`.
- Empty `tasks[]` for `task_list` source → 422 `{ error: "no tasks to infer from" }`.

## 7. Components

### 7.1 New

- **`escalon-web/src/components/wizard/InferLoadingRail.tsx`** (~80 LOC)
  - Props: `{ stage: "parse"|"synthesise"|"score"|"done"|"error", error?: string, onRetry: () => void, onContinue: () => void }`
  - 3-node horizontal rail with status text per node. Pulse on active, ✓ on done, ⚠ on error. Reuses `--color-mint` for done, `--color-status-error` for error, motion durations from design system §5.
  - On `stage === "error"`, renders `[ retry ]` + `[ continue with default ]` buttons under the rail.
- **`escalon-web/src/components/wizard/InferProvenanceBanner.tsx`** (~60 LOC)
  - Props: `{ provenance: InferProvenance | null, edited: boolean, errorMessage: string | null, onRetry?: () => void }`
  - Three modes:
    - `provenance && !edited`: "auto-filled from your tasks · {N} dimensions, weights normalized · `[see how]`"
    - `provenance && edited`: "edited from auto-fill · `[see original]`"
    - `errorMessage` (i.e. `inferError != null && provenance == null`): "auto-fill failed — using default · `[retry]`" → `[retry]` calls `onRetry` which dispatches `RETRY_INFER`.
  - `[see how]` popover anchored to button, shows task_family + family_rationale + per-criterion rationale list (from `state.rubric.criteria[].rationale`).
- **`escalon-web/src/lib/intake-infer.ts`** (~30 LOC)
  - Exports `inferRubric(req: InferRubricRequest): Promise<InferRubricResponse>`. Uses existing `http<>` helper from `lib/api.ts`.

### 7.2 Modified

- **`escalon-web/src/routes/RunsNew.tsx`**
  - Intercept the `next →` click on step 1: dispatch `INFER_START`, await `inferRubric`, then dispatch `INFER_SUCCESS` or `INFER_FAILURE`. Use `useEffect` keyed on `state.step === 2 && state.inferring` plus a ref-guard to avoid double-fires.
  - When rendering step 2: if `state.inferring || (state.step === 2 && state.inferError && !state.rubric.criteria.length)`, render `<InferLoadingRail/>` instead of `<StepRubric/>`.
- **`escalon-web/src/components/wizard/wizard-state.ts`**
  - Extend `UnifiedWizardState`, `UnifiedAction`, `unifiedWizardReducer` per §5.
  - Add helper `markEditedIfApplicable(s, draftPatch)` used by `SET_RUBRIC_CRITERIA` and `SET_CALIBRATION`.
- **`escalon-web/src/components/wizard/StepRubric.tsx`**
  - Render `<InferProvenanceBanner/>` above `<RubricEditor/>`.
- **`escalon-web/src/components/wizard/StepCalibrate.tsx`**
  - Render `<InferProvenanceBanner/>` above `<CalibrationTable/>`. Same component instance pattern.
- **`escalon-web/src/components/wizard/RubricEditor.tsx`**
  - Add `[▸ levels]` collapsible per criterion row revealing a 5-row sub-table: `score | label | example`. All editable. Default-collapsed.
  - Validate: if user expands and edits, ensure exactly 5 levels, scores 1..5 unique, all labels non-empty.
- **`escalon-web/src/components/wizard/CalibrationTable.tsx`**
  - Each `score` input cell shows `criterion.levels[score-1].label` on hover (native `title=` attr OK for v1).
- **`escalon-web/src/components/wizard/TaskListInput.parser.ts`**
  - Replace existing `DEFAULT_RUBRIC` const with `DEFAULT_QUALITY_CRITERION_WITH_LEVELS` (single source of truth). Also exported for reducer use.

### 7.3 Viewer-side touches (minimal)

- `escalon-web/src/components/viewer/RubricRail.tsx` and `RubricDiff.tsx`: use `criterion.levels ?? []` defensively. No UI change in this spec.

## 8. Tests

- **`wizard-state.spec.ts`** — extend with reducer tests:
  - `INFER_START` sets `inferring=true`
  - `INFER_SUCCESS` populates rubric/calibration/provenance, advances step, `inferEdited=false`
  - `INFER_FAILURE` sets `inferError`, leaves `inferring=false`
  - `SET_RUBRIC_CRITERIA` after `INFER_SUCCESS` sets `inferEdited=true`
  - `USE_DEFAULT_RUBRIC` seeds default + advances + `inferProvenance=null`
- **`infer-rubric.spec.ts`** (new) — mock fetch, assert `inferRubric` returns parsed `InferRubricResponse` and surfaces error messages on 4xx/5xx.
- **Backend**: `tests/intake/test_infer_rubric_v2.py` (new) — fixture LLM responses, assert N=5 criteria, 5 levels each, 3 calibration rows, task_family non-empty.

## 9. Out of scope (deferred)

- Persistent cache in `escalon.db` (in-memory `lru_cache` only for v1)
- Pre-warm on idle / debounced infer mid-typing on step 1 (only on `next →` click)
- Per-criterion `[ai]` chips (banner-only disclosure for v1)
- Streaming endpoint that fills criteria one at a time (single response for v1)
- Editing the `task_family` classification (display-only in popover)
- Codebase: `intent_expander` improvements (we use whatever it returns today)

## 10. Acceptance

A successful demo run looks like this:

1. Open `/runs/new`. Source = `task_list`.
2. Paste 6 tasks (e.g. API debugging examples), click `next →`.
3. Stage rail appears: `parse` ✓ → `synthesise` (pulse "deriving task family: API-chaining") ✓ → `score-anchor` (pulse "generating 5 dimensions + 3 calibration rows") ✓.
4. Wizard auto-advances to step 2. Banner: "auto-filled from your tasks · 5 dimensions, weights normalized · `[see how]`". Rubric editor shows 5 criteria like `API Selection Accuracy`, `Parameter Correctness`, `Error Recovery`, … with weights summing to 1.0. Each row has `[▸ levels]` revealing 5 verbalised tiers.
5. Click `[see how]` → popover shows `task_family: API-chaining` + family rationale + per-criterion rationale.
6. Click `next →`. Step 3 calibration table is pre-populated with 3 rows (one per first 3 user tasks), each scored across all 5 criteria.
7. Edit one calibration cell → banner morphs to "edited from auto-fill · `[see original]`".
8. Continue to step 4, submit run.

Failure path: simulate backend down → rail freezes red on `synthesise`, error text below, two buttons. `retry` re-fires. `continue with default` advances with single `quality` criterion + empty calibration + "auto-fill failed" banner.
