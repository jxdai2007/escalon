import { strict as assert } from "node:assert";
import { test } from "node:test";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  buildBakeoffRequestFromUnified,
  validateUnifiedStep,
} from "./wizard-state.ts";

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
