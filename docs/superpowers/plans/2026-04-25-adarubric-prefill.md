# AdaRubric Prefill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prefill `/runs/new` step 2 and step 3 from an AdaRubric-style inference pass that runs after step 1, shows a three-stage loading rail, exposes provenance, and falls back cleanly when inference fails.

**Architecture:** Keep the existing unified wizard and add a second intake path dedicated to rubric/calibration inference. Frontend state owns the infer lifecycle (`INFER_START → INFER_SUCCESS|INFER_FAILURE → USE_DEFAULT_RUBRIC|MARK_INFER_EDITED`), while the backend exposes `POST /api/intake/infer-rubric-v2` backed by `src/escalon/intake/spec_inference.py`. Shared type changes are additive: rubric criteria gain explicit 5-level scoring metadata, existing legacy `/api/intake/infer` types stay intact, and viewer code treats `levels` defensively so old data still renders.

**Tech Stack:** TypeScript, React 18, node:test via `tsx`, Vite 5, FastAPI, Pydantic v2, Python 3.12+, pytest.

**Spec:** `docs/superpowers/specs/2026-04-25-adarubric-prefill-design.md`

---

## File structure overview

**New files:**

| File | Responsibility |
|---|---|
| `escalon-web/src/lib/intake-infer.ts` | Client wrapper for `POST /api/intake/infer-rubric-v2` |
| `escalon-web/src/lib/intake-infer.spec.ts` | Request/response + error handling tests for the wrapper |
| `escalon-web/src/components/wizard/InferLoadingRail.tsx` | 3-stage parse/synthesise/score loading rail + retry/default actions |
| `escalon-web/src/components/wizard/InferProvenanceBanner.tsx` | Shared banner for step 2 / 3 provenance, edited-state, retry mode |
| `tests/intake/test_infer_rubric_v2.py` | Backend unit tests for the new inference flow |
| `tests/api/test_intake_infer_rubric_v2.py` | API tests for `POST /api/intake/infer-rubric-v2` |

**Modified files:**

| File | Change |
|---|---|
| `escalon-web/src/lib/types.ts` | Add `RubricLevel`, extend `RubricCriterion`, define `InferRubricRequest/Response` |
| `escalon-web/src/lib/api.ts` | Export `http` helper and wire `api.intake.inferRubricV2` |
| `escalon-web/src/components/wizard/TaskListInput.parser.ts` | Export a single shared default criterion with 5 levels |
| `escalon-web/src/components/wizard/wizard-state.ts` | Extend unified wizard state/actions/reducer for infer lifecycle |
| `escalon-web/src/components/wizard/wizard-state-unified.spec.ts` | Reducer/validation coverage for infer lifecycle |
| `escalon-web/src/routes/RunsNew.tsx` | Trigger infer on step-1 advance and render loading/failure rail |
| `escalon-web/src/components/wizard/StepRubric.tsx` | Show provenance banner above rubric editor |
| `escalon-web/src/components/wizard/StepCalibrate.tsx` | Show provenance banner above calibration table |
| `escalon-web/src/components/wizard/RubricEditor.tsx` | Add collapsible 5-level editor per criterion |
| `escalon-web/src/components/wizard/CalibrationTable.tsx` | Show rubric level labels on score hover |
| `escalon-web/src/components/viewer/RubricRail.tsx` | Treat `criterion.levels` as optional |
| `escalon-web/src/components/viewer/RubricDiff.tsx` | Treat `criterion.levels` as optional |
| `src/escalon/api/intake.py` | Add `POST /api/intake/infer-rubric-v2` request/response models |
| `src/escalon/intake/spec_inference.py` | Add `infer_rubric_v2` pipeline + helpers |
| `src/escalon/api/models.py` | Extend rubric schema with optional levels/rationale for transport |

---

## Tasks

### Task 0: Verify pre-state and freeze the current seam

Read the existing wizard + intake path first so every later task lands against the repo we actually have.

**Files:** read-only

- [ ] **Step 1: Verify the spec and current unified wizard files exist**

Run:
```bash
ls /Users/jollenshoulddai/Desktop/gamma/docs/superpowers/specs/2026-04-25-adarubric-prefill-design.md
ls /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/routes/RunsNew.tsx
ls /Users/jollenshoulddai/Desktop/gamma/src/escalon/api/intake.py
```
Expected: all three files exist.

- [ ] **Step 2: Read the current unified wizard reducer and confirm there is no infer lifecycle yet**

Run:
```bash
sed -n '320,520p' /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/wizard-state.ts
```
Expected: `UnifiedWizardState` has `rubric`, `calibration`, `models`, but no `inferring`, `inferError`, `inferProvenance`, or `inferEdited`.

- [ ] **Step 3: Read the current route and confirm step advancement is still a blind `GOTO_STEP`**

Run:
```bash
sed -n '1,220p' /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/routes/RunsNew.tsx
```
Expected: the `next →` button always dispatches `GOTO_STEP` and does not call any intake endpoint.

- [ ] **Step 4: Confirm the backend only exposes the legacy `/api/intake/infer` flow**

Run:
```bash
sed -n '1,220p' /Users/jollenshoulddai/Desktop/gamma/src/escalon/api/intake.py
```
Expected: `POST /api/intake/infer` and `POST /api/intake/expand-tasks` exist; `infer-rubric-v2` does not.

---

### Task 1: Add shared rubric-level types and one fallback criterion source of truth

Land the additive schema first so every later task can depend on it.

**Files:**
- Modify: `escalon-web/src/lib/types.ts`
- Modify: `escalon-web/src/components/wizard/TaskListInput.parser.ts`
- Modify: `src/escalon/api/models.py`
- Test: `escalon-web/src/components/wizard/TaskListInput.spec.ts`

- [ ] **Step 1: Write the failing frontend test for the default 5-level criterion**

Append to `escalon-web/src/components/wizard/TaskListInput.spec.ts`:

```ts
import { DEFAULT_QUALITY_CRITERION_WITH_LEVELS, parseTaskBlob } from "./TaskListInput.parser";

test("parseTaskBlob seeds each task with the shared 5-level default rubric", () => {
  const tasks = parseTaskBlob("first task\n\nsecond task");
  assert.equal(tasks.length, 2);
  assert.equal(tasks[0].rubric.criteria.length, 1);
  assert.equal(tasks[0].rubric.criteria[0].name, "quality");
  assert.equal(tasks[0].rubric.criteria[0].levels?.length, 5);
  assert.deepEqual(
    tasks[0].rubric.criteria[0].levels,
    DEFAULT_QUALITY_CRITERION_WITH_LEVELS.levels,
  );
});
```

- [ ] **Step 2: Run the test and confirm it fails**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/TaskListInput.spec.ts
```
Expected: FAIL because `DEFAULT_QUALITY_CRITERION_WITH_LEVELS` is not exported and `levels` does not exist yet.

- [ ] **Step 3: Extend the frontend types with rubric levels and the new infer payloads**

Edit `escalon-web/src/lib/types.ts`. Add:

```ts
export interface RubricLevel {
  score: 1 | 2 | 3 | 4 | 5;
  label: string;
  example: string;
}

export interface RubricCriterion {
  name: string;
  description: string;
  weight: number;
  levels?: RubricLevel[];
  rationale?: string;
}

export interface InferRubricRequest {
  source: BakeoffSource;
  description?: string;
  values_text?: string;
  tasks?: BakeoffTaskInput[];
  repo_url?: string;
  repo_path?: string;
}

export interface InferProvenance {
  task_family: string;
  family_rationale: string;
}

export interface InferRubricResponse {
  task_family: string;
  rubric: { criteria: RubricCriterion[] };
  calibration: {
    input: string;
    output: string;
    scores: Record<string, number>;
  }[];
  provenance: {
    synthesised_task_description: string;
    family_rationale: string;
  };
  warnings: string[];
}
```

Keep the legacy `IntakeInfer*` types untouched.

- [ ] **Step 4: Export one shared fallback criterion with 5 levels**

Replace `escalon-web/src/components/wizard/TaskListInput.parser.ts` with:

```ts
import type { BakeoffTaskInput, RubricCriterion } from "../../lib/types";

export const DEFAULT_QUALITY_CRITERION_WITH_LEVELS: RubricCriterion = {
  name: "quality",
  description: "overall output quality",
  weight: 1.0,
  levels: [
    { score: 1, label: "broken", example: "output is empty, irrelevant, or fails the task entirely" },
    { score: 2, label: "weak", example: "addresses the task but with major flaws or omissions" },
    { score: 3, label: "acceptable", example: "meets the basic requirement; serviceable but unremarkable" },
    { score: 4, label: "strong", example: "addresses the task well with minor room to improve" },
    { score: 5, label: "exemplary", example: "outstanding, complete, no obvious flaws" },
  ],
};

const DEFAULT_RUBRIC = { criteria: [DEFAULT_QUALITY_CRITERION_WITH_LEVELS] };
```

Leave `parseTaskBlob()` unchanged apart from using that shared constant.

- [ ] **Step 5: Mirror the additive schema in the backend transport model**

Edit `src/escalon/api/models.py`. Replace the existing rubric models with:

```python
class RubricLevel(BaseModel):
    score: int = Field(..., ge=1, le=5)
    label: str
    example: str


class RubricCriterion(BaseModel):
    name: str
    description: str
    weight: float = 1.0
    levels: list[RubricLevel] | None = None
    rationale: str | None = None
```

This remains backward-compatible because both new fields are optional on the backend transport model.

- [ ] **Step 6: Run the test and confirm it passes**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/TaskListInput.spec.ts
```
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/lib/types.ts \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/TaskListInput.parser.ts \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/TaskListInput.spec.ts \
  /Users/jollenshoulddai/Desktop/gamma/src/escalon/api/models.py
git commit -m "feat(rubric): add 5-level rubric metadata and shared default criterion"
```

---

### Task 2: Add the unified wizard infer lifecycle in pure state

Get the reducer right before wiring React to it.

**Files:**
- Modify: `escalon-web/src/components/wizard/wizard-state.ts`
- Test: `escalon-web/src/components/wizard/wizard-state-unified.spec.ts`

- [ ] **Step 1: Write the failing reducer tests**

Append to `escalon-web/src/components/wizard/wizard-state-unified.spec.ts`:

```ts
test("unified: INFER_START enters loading mode and clears prior error", () => {
  let s = initialUnifiedWizardState();
  s = { ...s, inferError: "LLM timeout" } as any;
  s = unifiedWizardReducer(s, { type: "INFER_START" } as any);
  assert.equal((s as any).inferring, true);
  assert.equal((s as any).inferError, null);
});

test("unified: INFER_SUCCESS seeds rubric + calibration + provenance and advances to step 2", () => {
  const payload = {
    task_family: "code-debugging",
    rubric: {
      criteria: [
        {
          name: "accuracy",
          description: "x",
          weight: 1,
          levels: [
            { score: 1, label: "broken", example: "x" },
            { score: 2, label: "weak", example: "x" },
            { score: 3, label: "acceptable", example: "x" },
            { score: 4, label: "strong", example: "x" },
            { score: 5, label: "exemplary", example: "x" },
          ],
          rationale: "important for debugging",
        },
      ],
    },
    calibration: [{ input: "i1", output: "o1", scores: { accuracy: 4 } }],
    provenance: {
      synthesised_task_description: "debug backend API tasks",
      family_rationale: "the tasks emphasize diagnosis and repair",
    },
    warnings: [],
  };
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "INFER_SUCCESS", payload } as any);
  assert.equal(s.step, 2);
  assert.equal((s as any).inferring, false);
  assert.equal(s.rubric.criteria.length, 1);
  assert.equal(s.calibration.length, 1);
  assert.equal((s as any).inferEdited, false);
  assert.equal((s as any).inferProvenance?.task_family, "code-debugging");
});

test("unified: editing inferred rubric marks inferEdited", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(
    s,
    {
      type: "INFER_SUCCESS",
      payload: {
        task_family: "general",
        rubric: { criteria: [{ name: "quality", description: "x", weight: 1 }] },
        calibration: [],
        provenance: {
          synthesised_task_description: "general task",
          family_rationale: "broad task family",
        },
        warnings: [],
      },
    } as any,
  );
  s = unifiedWizardReducer(
    s,
    { type: "SET_RUBRIC_CRITERIA", criteria: [{ name: "quality", description: "edited", weight: 1 }] },
  );
  assert.equal((s as any).inferEdited, true);
});

test("unified: USE_DEFAULT_RUBRIC seeds fallback criterion and keeps the error banner state", () => {
  let s = initialUnifiedWizardState();
  s = { ...s, inferError: "rubric schema invalid" } as any;
  s = unifiedWizardReducer(s, { type: "USE_DEFAULT_RUBRIC" } as any);
  assert.equal(s.step, 2);
  assert.equal(s.rubric.criteria[0].name, "quality");
  assert.equal(s.rubric.criteria[0].levels?.length, 5);
  assert.equal((s as any).inferProvenance, null);
  assert.equal((s as any).inferError, "rubric schema invalid");
});
```

- [ ] **Step 2: Run the test and confirm failure**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/wizard-state-unified.spec.ts
```
Expected: FAIL because the unified reducer has no infer fields or actions.

- [ ] **Step 3: Extend the unified wizard state and actions**

Edit the unified section of `escalon-web/src/components/wizard/wizard-state.ts`. Add:

```ts
import type { BakeoffCreateRequestV2, BakeoffSource, BakeoffTaskInput, InferRubricResponse, InferProvenance, RubricCriterion } from "../../lib/types";
import { DEFAULT_QUALITY_CRITERION_WITH_LEVELS } from "./TaskListInput.parser";

export interface UnifiedWizardState {
  step: UnifiedStep;
  source: BakeoffSource;
  description: string;
  values_text: string;
  repo_url: string;
  repo_path: string;
  tasks: BakeoffTaskInput[];
  rubric: UnifiedRubric;
  calibration: UnifiedCalibrationRow[];
  inferring: boolean;
  inferError: string | null;
  inferProvenance: InferProvenance | null;
  inferEdited: boolean;
  models: string[];
  evaluator: "rubric" | "council";
  submitting: boolean;
  submitError: string | null;
}
```

Initialize the new fields in `initialUnifiedWizardState()`:

```ts
inferring: false,
inferError: null,
inferProvenance: null,
inferEdited: false,
```

Extend `UnifiedAction` with:

```ts
| { type: "INFER_START" }
| { type: "INFER_SUCCESS"; payload: InferRubricResponse }
| { type: "INFER_FAILURE"; error: string }
| { type: "RETRY_INFER" }
| { type: "USE_DEFAULT_RUBRIC" }
| { type: "MARK_INFER_EDITED" }
```

- [ ] **Step 4: Implement the reducer transitions**

Add the reducer cases:

```ts
case "INFER_START":
case "RETRY_INFER":
  return { ...state, inferring: true, inferError: null };
case "INFER_SUCCESS":
  return {
    ...state,
    inferring: false,
    inferError: null,
    rubric: { criteria: action.payload.rubric.criteria },
    calibration: action.payload.calibration,
    inferProvenance: {
      task_family: action.payload.task_family,
      family_rationale: action.payload.provenance.family_rationale,
    },
    inferEdited: false,
    step: 2,
  };
case "INFER_FAILURE":
  return { ...state, inferring: false, inferError: action.error };
case "USE_DEFAULT_RUBRIC":
  return {
    ...state,
    inferring: false,
    rubric: { criteria: [DEFAULT_QUALITY_CRITERION_WITH_LEVELS] },
    calibration: [],
    inferProvenance: null,
    inferEdited: false,
    step: 2,
  };
case "SET_RUBRIC_CRITERIA":
  return {
    ...state,
    rubric: { criteria: action.criteria },
    inferEdited: state.inferProvenance && !state.inferEdited ? true : state.inferEdited,
  };
case "SET_CALIBRATION":
  return {
    ...state,
    calibration: action.calibration,
    inferEdited: state.inferProvenance && !state.inferEdited ? true : state.inferEdited,
  };
```

Do not clear `inferError` in `USE_DEFAULT_RUBRIC`; the banner needs it.

- [ ] **Step 5: Run the reducer tests and confirm green**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/wizard-state-unified.spec.ts
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/wizard-state.ts \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/wizard-state-unified.spec.ts
git commit -m "feat(wizard-state): add unified infer lifecycle for rubric prefill"
```

---

### Task 3: Add the frontend intake client for `infer-rubric-v2`

Keep the network boundary small and tested before wiring UI effects.

**Files:**
- Create: `escalon-web/src/lib/intake-infer.ts`
- Create: `escalon-web/src/lib/intake-infer.spec.ts`
- Modify: `escalon-web/src/lib/api.ts`

- [ ] **Step 1: Write the failing tests for the wrapper**

Create `escalon-web/src/lib/intake-infer.spec.ts`:

```ts
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { ApiError } from "./api";
import { inferRubric } from "./intake-infer";

test("inferRubric posts to /api/intake/infer-rubric-v2 and returns parsed JSON", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: any, init?: any) =>
    new Response(
      JSON.stringify({
        task_family: "api-chaining",
        rubric: { criteria: [{ name: "quality", description: "x", weight: 1 }] },
        calibration: [{ input: "i", output: "o", scores: { quality: 4 } }],
        provenance: {
          synthesised_task_description: "chain API tools reliably",
          family_rationale: "the tasks focus on choosing and parameterizing tools",
        },
        warnings: [],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ) as any;
  try {
    const out = await inferRubric({
      source: "intent",
      description: "build an API agent",
      values_text: "correctness",
    });
    assert.equal(out.task_family, "api-chaining");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("inferRubric surfaces ApiError message on failure", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: "LLM timeout" }), {
      status: 504,
      headers: { "Content-Type": "application/json" },
    }) as any;
  try {
    await assert.rejects(
      () => inferRubric({ source: "task_list", tasks: [] }),
      (err: unknown) => err instanceof ApiError && err.message === "LLM timeout",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
```

- [ ] **Step 2: Run the tests and confirm failure**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/lib/intake-infer.spec.ts
```
Expected: FAIL because the file does not exist yet.

- [ ] **Step 3: Export the shared HTTP helper and add an API method**

Edit `escalon-web/src/lib/api.ts`:

```ts
export async function http<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  // existing implementation unchanged
}
```

Also import the new request/response types and add:

```ts
import type { InferRubricRequest, InferRubricResponse } from "./types";

// inside api.intake
inferRubricV2(req: InferRubricRequest) {
  return http<InferRubricResponse>("POST", `/api/intake/infer-rubric-v2`, req);
},
```

- [ ] **Step 4: Implement the wrapper**

Create `escalon-web/src/lib/intake-infer.ts`:

```ts
import type { InferRubricRequest, InferRubricResponse } from "./types";
import { http } from "./api";

function trim(s?: string): string | undefined {
  const out = (s ?? "").trim();
  return out.length > 0 ? out : undefined;
}

export function inferRubric(req: InferRubricRequest): Promise<InferRubricResponse> {
  return http<InferRubricResponse>("POST", "/api/intake/infer-rubric-v2", {
    source: req.source,
    description: trim(req.description),
    values_text: trim(req.values_text),
    tasks: req.tasks,
    repo_url: trim(req.repo_url),
    repo_path: trim(req.repo_path),
  });
}
```

- [ ] **Step 5: Run the tests and confirm green**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/lib/intake-infer.spec.ts
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/lib/api.ts \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/lib/intake-infer.ts \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/lib/intake-infer.spec.ts
git commit -m "feat(intake): add frontend client for infer-rubric-v2"
```

---

### Task 4: Implement backend `infer_rubric_v2` logic with tests

Do the pure backend inference logic before adding the route.

**Files:**
- Modify: `src/escalon/intake/spec_inference.py`
- Test: `tests/intake/test_infer_rubric_v2.py`

- [ ] **Step 1: Write the failing backend unit tests**

Create `tests/intake/test_infer_rubric_v2.py`:

```python
from __future__ import annotations

import pytest

from escalon.intake.spec_inference import infer_rubric_v2


@pytest.mark.asyncio
async def test_infer_rubric_v2_intent_returns_5_criteria_and_3_calibration_rows():
    rubric_json = """
    {
      "task_family": "api-chaining",
      "rubric": {
        "criteria": [
          {"name": "api_selection_accuracy", "description": "x", "weight": 0.2,
           "levels": [
             {"score": 1, "label": "broken", "example": "x"},
             {"score": 2, "label": "weak", "example": "x"},
             {"score": 3, "label": "acceptable", "example": "x"},
             {"score": 4, "label": "strong", "example": "x"},
             {"score": 5, "label": "exemplary", "example": "x"}
           ],
           "rationale": "important"},
          {"name": "parameter_correctness", "description": "x", "weight": 0.2, "levels": [{"score": 1, "label": "broken", "example": "x"}, {"score": 2, "label": "weak", "example": "x"}, {"score": 3, "label": "acceptable", "example": "x"}, {"score": 4, "label": "strong", "example": "x"}, {"score": 5, "label": "exemplary", "example": "x"}], "rationale": "important"},
          {"name": "error_recovery", "description": "x", "weight": 0.2, "levels": [{"score": 1, "label": "broken", "example": "x"}, {"score": 2, "label": "weak", "example": "x"}, {"score": 3, "label": "acceptable", "example": "x"}, {"score": 4, "label": "strong", "example": "x"}, {"score": 5, "label": "exemplary", "example": "x"}], "rationale": "important"},
          {"name": "plan_quality", "description": "x", "weight": 0.2, "levels": [{"score": 1, "label": "broken", "example": "x"}, {"score": 2, "label": "weak", "example": "x"}, {"score": 3, "label": "acceptable", "example": "x"}, {"score": 4, "label": "strong", "example": "x"}, {"score": 5, "label": "exemplary", "example": "x"}], "rationale": "important"},
          {"name": "output_clarity", "description": "x", "weight": 0.2, "levels": [{"score": 1, "label": "broken", "example": "x"}, {"score": 2, "label": "weak", "example": "x"}, {"score": 3, "label": "acceptable", "example": "x"}, {"score": 4, "label": "strong", "example": "x"}, {"score": 5, "label": "exemplary", "example": "x"}], "rationale": "important"}
        ]
      },
      "provenance": {
        "synthesised_task_description": "Chain APIs to solve user requests",
        "family_rationale": "The tasks emphasize tool choice and recovery."
      }
    }
    """
    calibration_json = """
    {
      "calibration": [
        {"input": "debug task 1", "output": "ideal 1", "scores": {"api_selection_accuracy": 4}},
        {"input": "debug task 2", "output": "ideal 2", "scores": {"api_selection_accuracy": 5}},
        {"input": "debug task 3", "output": "ideal 3", "scores": {"api_selection_accuracy": 3}}
      ]
    }
    """

    class StubClient:
        def __init__(self) -> None:
            self.calls = 0

        async def complete(self, model, messages, **kwargs):
            self.calls += 1
            return rubric_json if self.calls == 1 else calibration_json

    out = await infer_rubric_v2(
        {
            "source": "describe",
            "description": "build an agent that debugs HTTP integrations",
            "values_text": "recover from failures cleanly",
        },
        client=StubClient(),
    )
    assert out["task_family"] == "api-chaining"
    assert len(out["rubric"]["criteria"]) == 5
    assert all(len(c["levels"]) == 5 for c in out["rubric"]["criteria"])
    assert len(out["calibration"]) == 3


@pytest.mark.asyncio
async def test_infer_rubric_v2_task_list_requires_non_empty_tasks():
    with pytest.raises(ValueError, match="no tasks to infer from"):
        await infer_rubric_v2({"source": "task_list", "tasks": []})
```

- [ ] **Step 2: Run the tests and confirm failure**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/intake/test_infer_rubric_v2.py -v
```
Expected: FAIL because `infer_rubric_v2` does not exist.

- [ ] **Step 3: Add source-derivation helpers and response parsing**

In `src/escalon/intake/spec_inference.py`, add helpers:

```python
from functools import lru_cache


def _derive_description_from_task_list(tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        raise ValueError("no tasks to infer from")
    rendered = "\n".join(
        f"- {t.get('title') or 'untitled'} :: {t.get('input') or ''}"
        for t in tasks
    )
    return f"Task family summary candidates:\n{rendered}"


async def _derive_synthesised_task_description(req: dict[str, Any], client: Any, model: str) -> str:
    source = req["source"]
    if source == "describe":
        return "\n".join(
            x for x in [(req.get("description") or "").strip(), (req.get("values_text") or "").strip()] if x
        )
    if source == "task_list":
        tasks = req.get("tasks") or []
        if not tasks:
          raise ValueError("no tasks to infer from")
        return _derive_description_from_task_list(tasks)
    if source == "codebase":
        from escalon.bakeoff.intent_expander import expand_intent_to_tasks
        repo_hint = (req.get("repo_url") or req.get("repo_path") or "").strip()
        tasks = await expand_intent_to_tasks(description=repo_hint, values_text=None, n=3)
        return "\n".join(t.input for t in tasks[:3])
    raise ValueError(f"unsupported source: {source}")
```

Then add JSON parsing helpers for the rubric payload and calibration payload rather than reusing the legacy spec inference parser.

- [ ] **Step 4: Implement `infer_rubric_v2`**

Still in `src/escalon/intake/spec_inference.py`, add:

```python
@lru_cache(maxsize=128)
def _cached_rubric_key(s: str) -> str:
    return s


async def infer_rubric_v2(
    req: dict[str, Any],
    *,
    client: Any = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> dict[str, Any]:
    cli = client or LLMClient()
    synthesized = await _derive_synthesised_task_description(req, cli, model)

    rubric_prompt = f"""Generate an AdaRubric-style rubric for this task family.

TASK DESCRIPTION:
{synthesized}

Return JSON only:
{{
  "task_family": "<short-label>",
  "rubric": {{
    "criteria": [
      {{
        "name": "<snake_case>",
        "description": "<one sentence>",
        "weight": <float>,
        "levels": [
          {{"score": 1, "label": "...", "example": "..."}},
          {{"score": 2, "label": "...", "example": "..."}},
          {{"score": 3, "label": "...", "example": "..."}},
          {{"score": 4, "label": "...", "example": "..."}},
          {{"score": 5, "label": "...", "example": "..."}}
        ],
        "rationale": "<why this criterion belongs>"
      }}
    ]
  }},
  "provenance": {{
    "synthesised_task_description": "<one paragraph>",
    "family_rationale": "<why these dimensions fit>"
  }}
}}"""
    raw_rubric = await cli.complete(model, [{"role": "user", "content": rubric_prompt}], max_tokens=2500, temperature=0.0)
    rubric_payload = _parse_json_object(raw_rubric)

    calibration_prompt = f"""Using this rubric, generate exactly 3 calibration anchors.

RUBRIC:
{json.dumps(rubric_payload["rubric"])}

Return JSON only:
{{"calibration":[{{"input":"...","output":"...","scores":{{"<criterion>":<1..5>}}}}]}}"""
    raw_calibration = await cli.complete(model, [{"role": "user", "content": calibration_prompt}], max_tokens=1800, temperature=0.0)
    calibration_payload = _parse_json_object(raw_calibration)

    return {
        "task_family": rubric_payload.get("task_family") or "general",
        "rubric": rubric_payload["rubric"],
        "calibration": calibration_payload["calibration"][:3],
        "provenance": rubric_payload["provenance"],
        "warnings": [],
    }
```

Implementation details to preserve from the spec:
1. `task_list` empty input raises `ValueError("no tasks to infer from")`.
2. Return exactly 3 calibration rows.
3. Normalize rubric weights to sum to `1.0` before returning.
4. Retry once on JSON parse failure before surfacing an exception.

- [ ] **Step 5: Run the backend unit tests**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/intake/test_infer_rubric_v2.py -v
```
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/src/escalon/intake/spec_inference.py \
  /Users/jollenshoulddai/Desktop/gamma/tests/intake/test_infer_rubric_v2.py
git commit -m "feat(intake): implement infer_rubric_v2 backend pipeline"
```

---

### Task 5: Expose `POST /api/intake/infer-rubric-v2`

Once the pure logic exists, add the HTTP contract and API tests.

**Files:**
- Modify: `src/escalon/api/intake.py`
- Create: `tests/api/test_intake_infer_rubric_v2.py`

- [ ] **Step 1: Write the failing API tests**

Create `tests/api/test_intake_infer_rubric_v2.py`:

```python
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "loops.db"))
    from escalon.api.main import app
    return TestClient(app)


def test_infer_rubric_v2_returns_prefill_payload(client, monkeypatch):
    monkeypatch.setattr(
        "escalon.api.intake.infer_rubric_v2",
        AsyncMock(
            return_value={
                "task_family": "code-debugging",
                "rubric": {"criteria": [{"name": "quality", "description": "x", "weight": 1.0, "levels": []}]},
                "calibration": [{"input": "i", "output": "o", "scores": {"quality": 4}}],
                "provenance": {
                    "synthesised_task_description": "debug HTTP agents",
                    "family_rationale": "the tasks reward diagnosis and repair",
                },
                "warnings": [],
            }
        ),
    )
    res = client.post("/api/intake/infer-rubric-v2", json={"source": "describe", "description": "debug APIs"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["task_family"] == "code-debugging"
    assert len(body["calibration"]) == 1


def test_infer_rubric_v2_422_on_empty_task_list(client):
    res = client.post("/api/intake/infer-rubric-v2", json={"source": "task_list", "tasks": []})
    assert res.status_code == 422
```

- [ ] **Step 2: Run the tests and confirm failure**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/api/test_intake_infer_rubric_v2.py -v
```
Expected: FAIL because the route does not exist.

- [ ] **Step 3: Add request/response models and the route**

Edit `src/escalon/api/intake.py`. Add:

```python
from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..intake.spec_inference import infer_rubric_v2


class InferRubricV2Request(BaseModel):
    source: str
    description: str | None = None
    values_text: str | None = None
    tasks: list[dict[str, Any]] | None = None
    repo_url: str | None = None
    repo_path: str | None = None

    @model_validator(mode="after")
    def validate_source_payload(self) -> "InferRubricV2Request":
        if self.source == "task_list" and not self.tasks:
            raise ValueError("no tasks to infer from")
        if self.source == "describe" and not (self.description or "").strip():
            raise ValueError("description is required")
        if self.source == "codebase" and not ((self.repo_url or "").strip() or (self.repo_path or "").strip()):
            raise ValueError("repo_url or repo_path is required")
        return self


class InferRubricV2Response(BaseModel):
    task_family: str
    rubric: dict[str, Any]
    calibration: list[dict[str, Any]]
    provenance: dict[str, Any]
    warnings: list[str]


@router.post("/infer-rubric-v2", response_model=InferRubricV2Response)
async def post_infer_rubric_v2(req: InferRubricV2Request = Body(...)) -> InferRubricV2Response:
    try:
        payload = await infer_rubric_v2(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except TimeoutError as e:
        raise HTTPException(status_code=504, detail="LLM timeout") from e
    return InferRubricV2Response(**payload)
```

- [ ] **Step 4: Run the API tests**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest tests/api/test_intake_infer_rubric_v2.py -v
```
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/src/escalon/api/intake.py \
  /Users/jollenshoulddai/Desktop/gamma/tests/api/test_intake_infer_rubric_v2.py
git commit -m "feat(api/intake): add infer-rubric-v2 endpoint"
```

---

### Task 6: Wire `RunsNew` to the infer lifecycle and loading rail

Now connect state + network + navigation semantics.

**Files:**
- Modify: `escalon-web/src/routes/RunsNew.tsx`
- Create: `escalon-web/src/components/wizard/InferLoadingRail.tsx`

- [ ] **Step 1: Write the failing route-level test in the reducer seam**

Append to `escalon-web/src/components/wizard/wizard-state-unified.spec.ts`:

```ts
test("unified: step 1 can validate tasks before infer begins", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [{ id: "t1", title: "t", task_type: "creative", input: "x", ideal_output: null, ideal_output_source: "user", rubric: { criteria: [] }, source_files: [], accepted: true }] as any });
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, true);
});
```

This is a small guard to keep the route work anchored to the existing state machine.

- [ ] **Step 2: Implement the loading rail component**

Create `escalon-web/src/components/wizard/InferLoadingRail.tsx`:

```tsx
type Stage = "parse" | "synthesise" | "score" | "done" | "error";

interface Props {
  stage: Stage;
  error?: string;
  onRetry: () => void;
  onContinue: () => void;
}

const ORDER = ["parse", "synthesise", "score"] as const;
const LABELS = {
  parse: "reading tasks",
  synthesise: "deriving task family",
  score: "generating rubric + anchors",
};

export default function InferLoadingRail({ stage, error, onRetry, onContinue }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>deriving rubric</h2>
        <p>showing the setup work as it happens.</p>
      </div>
      <div className="wizard-card-body">
        <div className="infer-rail">
          {ORDER.map((name, index) => {
            const done = stage === "done" || ORDER.indexOf(stage as any) > index;
            const active = stage === name;
            const failed = stage === "error" && index === 1;
            return (
              <div key={name} className={`infer-node ${done ? "done" : ""} ${active ? "active" : ""} ${failed ? "error" : ""}`}>
                <div className="infer-node-dot">{done ? "✓" : failed ? "!" : "●"}</div>
                <div className="infer-node-label">{LABELS[name]}</div>
              </div>
            );
          })}
        </div>
        {stage === "error" && (
          <>
            <p className="error">{error ?? "rubric inference failed"}</p>
            <div className="wizard-nav">
              <button type="button" className="btn-secondary" onClick={onRetry}>retry</button>
              <button type="button" className="btn-ghost" onClick={onContinue}>continue with default</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Wire the route to call `inferRubric` on step-1 advance**

Edit `escalon-web/src/routes/RunsNew.tsx`:

```tsx
import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import InferLoadingRail from "@/components/wizard/InferLoadingRail";
import { inferRubric } from "@/lib/intake-infer";
import { ApiError } from "@/lib/api";
```

Add stage state and a request guard:

```tsx
const inferKeyRef = useRef<string | null>(null);
const [inferStage, setInferStage] = useState<"parse" | "synthesise" | "score" | "done" | "error">("parse");
```

Add a helper:

```tsx
function buildInferPayload() {
  return {
    source: state.source,
    description: state.description,
    values_text: state.values_text,
    tasks: state.tasks.filter((t) => t.accepted),
    repo_url: state.repo_url,
    repo_path: state.repo_path,
  } as const;
}
```

Replace the `next →` behavior with:

```tsx
onClick={() => {
  if (state.step === 1) {
    dispatch({ type: "INFER_START" } as any);
    setInferStage("parse");
    dispatch({ type: "GOTO_STEP", step: 2 });
    return;
  }
  dispatch({ type: "GOTO_STEP", step: (state.step + 1) as UnifiedStep });
}}
```

Then add:

```tsx
useEffect(() => {
  if (!(state.step === 2 && (state as any).inferring)) return;
  const payload = buildInferPayload();
  const key = JSON.stringify(payload);
  if (inferKeyRef.current === key) return;
  inferKeyRef.current = key;

  let cancelled = false;
  setInferStage("parse");
  const t1 = window.setTimeout(() => !cancelled && setInferStage("synthesise"), 200);
  const t2 = window.setTimeout(() => !cancelled && setInferStage("score"), 800);

  inferRubric(payload)
    .then((resp) => {
      if (cancelled) return;
      setInferStage("done");
      window.setTimeout(() => dispatch({ type: "INFER_SUCCESS", payload: resp } as any), 300);
    })
    .catch((err: unknown) => {
      if (cancelled) return;
      inferKeyRef.current = null;
      setInferStage("error");
      dispatch({
        type: "INFER_FAILURE",
        error: err instanceof ApiError ? err.message : "rubric inference failed",
      } as any);
    });

  return () => {
    cancelled = true;
    window.clearTimeout(t1);
    window.clearTimeout(t2);
  };
}, [state.step, (state as any).inferring, state.source, state.description, state.values_text, state.repo_url, state.repo_path, state.tasks]);
```

- [ ] **Step 4: Render the loading and failure states in step 2**

Still in `RunsNew.tsx`, change step 2 rendering to:

```tsx
{state.step === 2 && (state as any).inferring ? (
  <InferLoadingRail
    stage={inferStage}
    error={(state as any).inferError ?? undefined}
    onRetry={() => {
      inferKeyRef.current = null;
      dispatch({ type: "RETRY_INFER" } as any);
    }}
    onContinue={() => dispatch({ type: "USE_DEFAULT_RUBRIC" } as any)}
  />
) : (
  state.step === 2 && <StepRubric state={state} dispatch={dispatch} />
)}
```

- [ ] **Step 5: Run the reducer test and a full frontend typecheck**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/wizard-state-unified.spec.ts
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```
Expected: tests pass and build succeeds.

- [ ] **Step 6: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/routes/RunsNew.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/InferLoadingRail.tsx
git commit -m "feat(runs-new): trigger rubric prefill inference on step-1 advance"
```

---

### Task 7: Add provenance banner and editable rubric levels

Finish the visible product behavior in step 2 and step 3.

**Files:**
- Create: `escalon-web/src/components/wizard/InferProvenanceBanner.tsx`
- Modify: `escalon-web/src/components/wizard/StepRubric.tsx`
- Modify: `escalon-web/src/components/wizard/StepCalibrate.tsx`
- Modify: `escalon-web/src/components/wizard/RubricEditor.tsx`
- Modify: `escalon-web/src/components/wizard/CalibrationTable.tsx`

- [ ] **Step 1: Implement the shared provenance banner**

Create `escalon-web/src/components/wizard/InferProvenanceBanner.tsx`:

```tsx
import { useMemo, useState } from "react";
import type { InferProvenance, RubricCriterion } from "@/lib/types";

interface Props {
  provenance: InferProvenance | null;
  criteria: RubricCriterion[];
  edited: boolean;
  errorMessage: string | null;
  onRetry?: () => void;
}

export default function InferProvenanceBanner({ provenance, criteria, edited, errorMessage, onRetry }: Props) {
  const [open, setOpen] = useState(false);
  if (errorMessage) {
    return (
      <div className="inline-banner error">
        <span>auto-fill failed — using default</span>
        {onRetry && <button type="button" className="btn-link" onClick={onRetry}>retry</button>}
      </div>
    );
  }
  if (!provenance) return null;

  const label = edited ? "edited from auto-fill" : "auto-filled from your tasks";
  const action = edited ? "see original" : "see how";

  return (
    <div className="inline-banner">
      <span>{label} · {criteria.length} dimensions, weights normalized</span>
      <button type="button" className="btn-link" onClick={() => setOpen((v) => !v)}>{action}</button>
      {open && (
        <div className="popover-card">
          <p><strong>task family:</strong> {provenance.task_family}</p>
          <p>{provenance.family_rationale}</p>
          <ul>
            {criteria.map((c) => (
              <li key={c.name}><strong>{c.name}</strong>: {c.rationale ?? c.description}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: Render the banner in step 2 and step 3**

Edit `StepRubric.tsx`:

```tsx
import InferProvenanceBanner from "./InferProvenanceBanner";

<InferProvenanceBanner
  provenance={(state as any).inferProvenance}
  criteria={state.rubric.criteria}
  edited={(state as any).inferEdited}
  errorMessage={(state as any).inferProvenance ? null : (state as any).inferError}
  onRetry={() => dispatch({ type: "RETRY_INFER" } as any)}
/>
```

Place it above `<RubricEditor />`.

Edit `StepCalibrate.tsx` with the same component above `<CalibrationTable />`.

- [ ] **Step 3: Extend `RubricEditor` to edit the 5 levels**

Edit `escalon-web/src/components/wizard/RubricEditor.tsx`. Replace the prop type with `RubricCriterion[]`. Add:

```tsx
import { useState } from "react";
import type { RubricCriterion, RubricLevel } from "../../lib/types";

const DEFAULT_LEVELS: RubricLevel[] = [
  { score: 1, label: "broken", example: "" },
  { score: 2, label: "weak", example: "" },
  { score: 3, label: "acceptable", example: "" },
  { score: 4, label: "strong", example: "" },
  { score: 5, label: "exemplary", example: "" },
];
```

Inside the row render, add:

```tsx
<details className="rubric-levels">
  <summary>levels</summary>
  {(c.levels ?? DEFAULT_LEVELS).map((level, levelIndex) => (
    <div className="rubric-level-row" key={level.score}>
      <span>{level.score}</span>
      <input
        className="input-sm"
        value={level.label}
        onChange={(e) => {
          const nextLevels = (c.levels ?? DEFAULT_LEVELS).slice();
          nextLevels[levelIndex] = { ...nextLevels[levelIndex], label: e.target.value };
          update(i, { levels: nextLevels });
        }}
      />
      <input
        className="input-sm"
        value={level.example}
        onChange={(e) => {
          const nextLevels = (c.levels ?? DEFAULT_LEVELS).slice();
          nextLevels[levelIndex] = { ...nextLevels[levelIndex], example: e.target.value };
          update(i, { levels: nextLevels });
        }}
      />
    </div>
  ))}
</details>
```

When `add()` creates a new criterion, seed `levels: DEFAULT_LEVELS`.

- [ ] **Step 4: Surface level labels on score hover in the calibration table**

Edit `escalon-web/src/components/wizard/CalibrationTable.tsx`. Change the score cell to:

```tsx
<input
  key={c.name}
  className="input-sm input-num"
  type="number"
  min="1"
  max="5"
  title={c.levels?.find((level) => level.score === (row.scores[c.name] ?? 3))?.label ?? ""}
  value={row.scores[c.name] ?? 3}
  onChange={(e) =>
    update(i, {
      scores: { ...row.scores, [c.name]: Number(e.target.value) || 0 },
    })
  }
/>
```

- [ ] **Step 5: Run targeted tests and build**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test src/components/wizard/TaskListInput.spec.ts src/components/wizard/wizard-state-unified.spec.ts
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```
Expected: PASS and build succeeds.

- [ ] **Step 6: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/InferProvenanceBanner.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/StepRubric.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/StepCalibrate.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/RubricEditor.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/wizard/CalibrationTable.tsx
git commit -m "feat(wizard): show infer provenance and editable rubric levels"
```

---

### Task 8: Make viewer rubric surfaces tolerant of the new schema

Small compatibility pass so the rest of the app keeps working while old and new rubric shapes coexist.

**Files:**
- Modify: `escalon-web/src/components/viewer/RubricRail.tsx`
- Modify: `escalon-web/src/components/viewer/RubricDiff.tsx`

- [ ] **Step 1: Read the viewer components and locate direct rubric field access**

Run:
```bash
sed -n '1,220p' /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/viewer/RubricRail.tsx
sed -n '1,220p' /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/viewer/RubricDiff.tsx
```
Expected: both files read `criterion.name`, `description`, and `weight`; neither should require `levels`, but confirm there is no assumption that extra keys break rendering.

- [ ] **Step 2: Add defensive `levels ?? []` handling anywhere criteria are mapped**

Use the local criterion copy pattern:

```tsx
const levels = criterion.levels ?? [];
```

Only use it where helpful for future rendering; do not redesign the viewer UI in this task.

- [ ] **Step 3: Run a full frontend build**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```
Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/viewer/RubricRail.tsx \
  /Users/jollenshoulddai/Desktop/gamma/escalon-web/src/components/viewer/RubricDiff.tsx
git commit -m "chore(viewer): tolerate rubric level metadata"
```

---

### Task 9: End-to-end verification

Do not claim this feature works until both targeted tests and the user-visible flow are exercised.

**Files:** none

- [ ] **Step 1: Run backend tests for the new intake path**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma && uv run pytest \
  tests/intake/test_infer_rubric_v2.py \
  tests/api/test_intake_infer_rubric_v2.py \
  tests/api/test_intake.py \
  -v
```
Expected: all green.

- [ ] **Step 2: Run frontend tests for the new wizard behavior**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx tsx --test \
  src/components/wizard/TaskListInput.spec.ts \
  src/components/wizard/wizard-state-unified.spec.ts \
  src/lib/intake-infer.spec.ts
```
Expected: all green.

- [ ] **Step 3: Run a production build**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```
Expected: PASS.

- [ ] **Step 4: Run the app locally and walk the happy path**

Run:
```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run dev
```
Expected: Vite dev server starts. Then in the browser:
1. Open `/runs/new`.
2. Choose `task_list`.
3. Paste 3+ tasks.
4. Click `next →`.
5. Confirm loading rail appears, then step 2 is prefilled with 5 criteria and `[see how]`.
6. Continue to step 3 and confirm 3 calibration rows are prefilled.
7. Edit one score cell and confirm the banner changes to `edited from auto-fill`.

- [ ] **Step 5: Verify the failure path**

Temporary manual check: stop the backend or monkeypatch the route to 504, then repeat step 1. Confirm:
1. Rail shows error state.
2. `retry` triggers a new request.
3. `continue with default` advances with a single `quality` criterion and an error banner.

- [ ] **Step 6: Commit verification-only notes if needed**

If small CSS or copy fixes are needed after manual QA, land them in a final cleanup commit:

```bash
git add -A
git commit -m "fix(wizard): polish rubric prefill loading and banner states"
```

---

## Self-review

### Spec coverage

- Spec §4.1 trigger on step-1 advance: Task 6.
- Spec §4.2 loading rail: Task 6.
- Spec §4.3 failure and default fallback: Tasks 2 and 6.
- Spec §4.4 provenance banner + editable rubric levels: Task 7.
- Spec §4.5 prefilled calibration rows and edited-state: Tasks 2, 4, 7.
- Spec §5 schema changes: Tasks 1 and 2.
- Spec §6 backend endpoint + logic + error contract: Tasks 4 and 5.
- Spec §7 component list: Tasks 3, 6, 7, 8.
- Spec §8 tests: Tasks 1 through 5 and 9.

No spec gaps remain.

### Placeholder scan

- No `TODO` / `TBD` placeholders.
- Every code-changing step includes concrete code.
- Every test step includes an exact command and expected result.

### Type consistency

- Frontend consistently uses `InferRubricRequest`, `InferRubricResponse`, `InferProvenance`, `RubricLevel`.
- Unified reducer uses `INFER_START`, `INFER_SUCCESS`, `INFER_FAILURE`, `RETRY_INFER`, `USE_DEFAULT_RUBRIC`, `MARK_INFER_EDITED`.
- Shared fallback criterion is consistently named `DEFAULT_QUALITY_CRITERION_WITH_LEVELS`.

---

Plan complete and saved to `docs/superpowers/plans/2026-04-25-adarubric-prefill.md`. Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
