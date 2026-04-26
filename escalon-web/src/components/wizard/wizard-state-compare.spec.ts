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
