import { strict as assert } from "node:assert";
import { test } from "node:test";
import { DEFAULT_QUALITY_CRITERION_WITH_LEVELS } from "./TaskListInput.parser.ts";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  buildBakeoffRequestFromUnified,
  validateUnifiedStep,
} from "./wizard-state.ts";
import type { InferRubricResponse, RubricCriterion } from "../../lib/types";

const inferredCriteria: RubricCriterion[] = [
  { name: "accuracy", description: "gets the facts right", weight: 0.6 },
  { name: "clarity", description: "easy to follow", weight: 0.4 },
];

const inferResponse: InferRubricResponse = {
  task_family: "task-eval",
  rubric: { criteria: inferredCriteria },
  calibration: [
    {
      input: "input 1",
      output: "output 1",
      scores: { accuracy: 4, clarity: 3 },
    },
  ],
  provenance: {
    synthesised_task_description: "Summarize support tickets.",
    family_rationale: "The tasks focus on applied text evaluation.",
  },
  warnings: [],
};

test("unified: starts at step 1, source=task_list by default", () => {
  const s = initialUnifiedWizardState();
  assert.equal(s.step, 1);
  assert.equal(s.source, "task_list");
});

test("unified: SET_SOURCE preserves models + rubric", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1", "m2"] });
  s = unifiedWizardReducer(s, { type: "SET_RUBRIC_CRITERIA", criteria: [{ name: "c", description: "d", weight: 1 }] });
  s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "intent" });
  assert.deepEqual(s.models, ["m1", "m2"]);
  assert.equal(s.rubric.criteria.length, 1);
});

test("unified: validate step 1 task_list with no tasks fails", () => {
  const s = initialUnifiedWizardState();
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, false);
});

test("unified: validate step 2 with empty rubric fails", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [{ id: "t1", accepted: true } as any] });
  const v = validateUnifiedStep(s, 2);
  assert.equal(v.ok, false);
});

test("unified: validate step 3 hard-blocks 0 anchors, soft-warns < 2", () => {
  const s = initialUnifiedWizardState();
  const v0 = validateUnifiedStep({ ...s, calibration: [] }, 3);
  assert.equal(v0.ok, false);
  const v1 = validateUnifiedStep({ ...s, calibration: [{ input: "i", output: "o", scores: { c: 3 } }] }, 3);
  assert.equal(v1.ok, true);
  assert.ok(v1.warning);
});

test("unified: buildBakeoffRequestFromUnified routes task_list source", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [{ id: "t1", accepted: true } as any] });
  s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
  const req = buildBakeoffRequestFromUnified(s);
  assert.equal(req.source, "task_list");
  assert.equal(req.tasks?.length, 1);
});

test("unified: buildBakeoffRequestFromUnified routes intent source", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "intent" });
  s = unifiedWizardReducer(s, { type: "SET_DESCRIPTION", description: "do this" });
  s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
  const req = buildBakeoffRequestFromUnified(s);
  assert.equal(req.source, "intent");
  assert.equal(req.description, "do this");
});

test("unified: buildBakeoffRequestFromUnified routes codebase source", () => {
  let s = initialUnifiedWizardState();
  s = unifiedWizardReducer(s, { type: "SET_SOURCE", source: "codebase" });
  s = unifiedWizardReducer(s, { type: "SET_REPO", repo_url: "https://x/y" });
  s = unifiedWizardReducer(s, { type: "SET_MODELS", models: ["m1"] });
  const req = buildBakeoffRequestFromUnified(s);
  assert.equal(req.source, "codebase");
  assert.equal(req.repo_url, "https://x/y");
});

test("unified: INFER_START enters loading mode and clears prior error", () => {
  const s = unifiedWizardReducer(
    {
      ...initialUnifiedWizardState(),
      inferring: false,
      inferError: "old error",
    },
    { type: "INFER_START" },
  );

  assert.equal(s.inferring, true);
  assert.equal(s.inferError, null);
});

test("unified: INFER_SUCCESS seeds rubric, calibration, provenance, and advances to step 2", () => {
  const s = unifiedWizardReducer(
    {
      ...initialUnifiedWizardState(),
      step: 1,
      inferring: true,
      inferError: "old error",
      inferEdited: true,
    },
    { type: "INFER_SUCCESS", payload: inferResponse },
  );

  assert.equal(s.inferring, false);
  assert.equal(s.inferError, null);
  assert.equal(s.step, 2);
  assert.deepEqual(s.rubric.criteria, inferredCriteria);
  assert.deepEqual(s.calibration, inferResponse.calibration);
  assert.deepEqual(s.inferProvenance, {
    task_family: inferResponse.task_family,
    family_rationale: inferResponse.provenance.family_rationale,
  });
  assert.equal(s.inferEdited, false);
});

test("unified: editing inferred rubric marks inferEdited", () => {
  let s = unifiedWizardReducer(initialUnifiedWizardState(), {
    type: "INFER_SUCCESS",
    payload: inferResponse,
  });

  s = unifiedWizardReducer(s, {
    type: "SET_RUBRIC_CRITERIA",
    criteria: [{ name: "coverage", description: "covers the task", weight: 1 }],
  });
  assert.equal(s.inferEdited, true);

  s = unifiedWizardReducer(
    {
      ...initialUnifiedWizardState(),
      inferProvenance: { task_family: "family", family_rationale: "why" },
      inferEdited: false,
    },
    {
      type: "SET_CALIBRATION",
      calibration: [{ input: "i", output: "o", scores: { quality: 4 } }],
    },
  );
  assert.equal(s.inferEdited, true);
});

test("unified: success then retry then failure clears stale inferred data", () => {
  let s = unifiedWizardReducer(initialUnifiedWizardState(), {
    type: "INFER_SUCCESS",
    payload: inferResponse,
  });

  s = unifiedWizardReducer(s, { type: "RETRY_INFER" });
  assert.equal(s.inferring, true);
  assert.equal(s.inferError, null);
  assert.deepEqual(s.rubric.criteria, []);
  assert.deepEqual(s.calibration, []);
  assert.equal(s.inferProvenance, null);
  assert.equal(s.inferEdited, false);

  s = unifiedWizardReducer(s, { type: "INFER_FAILURE", error: "retry failed" });
  assert.equal(s.inferring, false);
  assert.equal(s.inferError, "retry failed");
  assert.deepEqual(s.rubric.criteria, []);
  assert.deepEqual(s.calibration, []);
  assert.equal(s.inferProvenance, null);
  assert.equal(s.inferEdited, false);
});

test("unified: success then retry then use default rubric replaces stale inferred data", () => {
  let s = unifiedWizardReducer(initialUnifiedWizardState(), {
    type: "INFER_SUCCESS",
    payload: inferResponse,
  });

  s = unifiedWizardReducer(s, { type: "RETRY_INFER" });
  s = unifiedWizardReducer(s, { type: "USE_DEFAULT_RUBRIC" });

  assert.equal(s.inferring, false);
  assert.equal(s.step, 2);
  assert.deepEqual(s.rubric.criteria, [DEFAULT_QUALITY_CRITERION_WITH_LEVELS]);
  assert.deepEqual(s.calibration, []);
  assert.equal(s.inferProvenance, null);
  assert.equal(s.inferEdited, false);
});

test("unified: USE_DEFAULT_RUBRIC seeds fallback criterion and preserves error state", () => {
  const s = unifiedWizardReducer(
    {
      ...initialUnifiedWizardState(),
      inferring: true,
      inferError: "infer failed upstream",
      inferProvenance: { task_family: "family", family_rationale: "why" },
      inferEdited: true,
      step: 1,
    },
    { type: "USE_DEFAULT_RUBRIC" },
  );

  assert.equal(s.inferring, false);
  assert.equal(s.inferError, "infer failed upstream");
  assert.equal(s.step, 2);
  assert.deepEqual(s.rubric.criteria, [DEFAULT_QUALITY_CRITERION_WITH_LEVELS]);
  assert.deepEqual(s.calibration, []);
  assert.equal(s.inferProvenance, null);
  assert.equal(s.inferEdited, false);
});
