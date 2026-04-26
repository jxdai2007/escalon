import { strict as assert } from "node:assert";
import { test } from "node:test";

import type { InferRubricResponse } from "@/lib/types";
import {
  shouldShowInferRail,
  startInferRun,
  type InferStage,
} from "./RunsNew.infer";
import { initialUnifiedWizardState } from "@/components/wizard/wizard-state";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function createScheduler() {
  let nextId = 1;
  const tasks = new Map<number, () => void>();
  return {
    schedule(fn: () => void) {
      const id = nextId++;
      tasks.set(id, fn);
      return id;
    },
    clear(id: number) {
      tasks.delete(id);
    },
    flushAll() {
      for (const [id, fn] of [...tasks.entries()]) {
        tasks.delete(id);
        fn();
      }
    },
  };
}

const response: InferRubricResponse = {
  task_family: "task-eval",
  rubric: { criteria: [{ name: "quality", description: "good", weight: 1 }] },
  calibration: [{ input: "i", output: "o", scores: { quality: 4 } }],
  provenance: {
    synthesised_task_description: "do the task well",
    family_rationale: "clear textual evaluation",
  },
  warnings: [],
};

test("shouldShowInferRail depends on infer state, not empty rubric", () => {
  const state = {
    ...initialUnifiedWizardState(),
    step: 2 as const,
    inferring: false,
    inferError: null,
    rubric: { criteria: [] },
  };

  assert.equal(shouldShowInferRail(state), false);
  assert.equal(shouldShowInferRail({ ...state, inferring: true }), true);
  assert.equal(shouldShowInferRail({ ...state, inferError: "timeout" }), true);
});

test("startInferRun ignores stale success after retry starts a newer run", async () => {
  const scheduler = createScheduler();
  const runRef = { current: 0 };
  const first = deferred<InferRubricResponse>();
  const second = deferred<InferRubricResponse>();
  const seen: Array<{ type: string; value?: InferStage | InferRubricResponse | string }> = [];

  startInferRun({
    request: { source: "task_list", tasks: [{ input: "a", ideal_output: null }] },
    runRef,
    infer: async () => first.promise,
    setStage: (stage) => seen.push({ type: "stage", value: stage }),
    onSuccess: (payload) => seen.push({ type: "success", value: payload }),
    onFailure: (error) => seen.push({ type: "failure", value: error }),
    schedule: (fn) => scheduler.schedule(fn),
    clearSchedule: (id) => scheduler.clear(id),
  });

  startInferRun({
    request: { source: "task_list", tasks: [{ input: "b", ideal_output: null }] },
    runRef,
    infer: async () => second.promise,
    setStage: (stage) => seen.push({ type: "stage", value: stage }),
    onSuccess: (payload) => seen.push({ type: "success", value: payload }),
    onFailure: (error) => seen.push({ type: "failure", value: error }),
    schedule: (fn) => scheduler.schedule(fn),
    clearSchedule: (id) => scheduler.clear(id),
  });

  first.resolve(response);
  await first.promise;
  await Promise.resolve();
  scheduler.flushAll();

  assert.equal(seen.some((entry) => entry.type === "success"), false);

  second.resolve(response);
  await second.promise;
  await Promise.resolve();
  scheduler.flushAll();

  assert.equal(
    seen.filter((entry) => entry.type === "success").length,
    1,
  );
});

test("startInferRun ignores settled callbacks after cancellation", async () => {
  const scheduler = createScheduler();
  const runRef = { current: 0 };
  const pending = deferred<InferRubricResponse>();
  const seen: Array<{ type: string; value?: InferStage | InferRubricResponse | string }> = [];

  const cancel = startInferRun({
    request: { source: "describe", description: "summarize" },
    runRef,
    infer: async () => pending.promise,
    setStage: (stage) => seen.push({ type: "stage", value: stage }),
    onSuccess: (payload) => seen.push({ type: "success", value: payload }),
    onFailure: (error) => seen.push({ type: "failure", value: error }),
    schedule: (fn) => scheduler.schedule(fn),
    clearSchedule: (id) => scheduler.clear(id),
  });

  cancel();
  pending.resolve(response);
  await pending.promise;
  await Promise.resolve();
  scheduler.flushAll();

  assert.deepEqual(
    seen.filter((entry) => entry.type === "success" || entry.type === "failure"),
    [],
  );
});
