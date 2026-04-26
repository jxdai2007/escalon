import { strict as assert } from "node:assert";
import { test } from "node:test";
import { DEFAULT_QUALITY_CRITERION_WITH_LEVELS } from "./TaskListInput.parser.ts";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  buildBakeoffRequestFromUnified,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  buildLoopRequestFromUnified,
  validateUnifiedStep,
  type UnifiedWizardState,
} from "./wizard-state.ts";
import type { BakeoffSource, InferRubricResponse, RubricCriterion } from "../../lib/types";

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
  s = unifiedWizardReducer(s, { type: "SET_GOAL", goal: "optimize" });
  s = unifiedWizardReducer(s, { type: "SET_TASKS", tasks: [{ id: "t1", accepted: true } as any] });
  const v = validateUnifiedStep(s, 2);
  assert.equal(v.ok, false);
});

test("unified: validate step 3 hard-blocks 0 anchors, soft-warns < 2", () => {
  const s = unifiedWizardReducer(initialUnifiedWizardState(), { type: "SET_GOAL", goal: "optimize" });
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

// ─── T2.4 tests ──────────────────────────────────────────────────────────

test("buildLoopRequestFromUnified maps accepted tasks to eval_source rows", () => {
  const s = {
    ...initialUnifiedWizardState(),
    goal: "optimize" as const,
    tasks: [
      { input: "fix bug in auth", accepted: true, expected: "" },
      { input: "add tests", accepted: false, expected: "" },
    ],
    rubric: { criteria: [{ name: "correctness", weight: 1.0, description: "" }] },
  };
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const req = (buildLoopRequestFromUnified as any)(s);
  assert.equal(req.eval_source.kind, "manual");
  assert.equal(req.eval_source.rows.length, 1);
  assert.equal((req.eval_source.rows as { input: string }[])[0].input, "fix bug in auth");
  assert.equal(req.source.kind, "describe");
});

test("validateUnifiedStep step 4 passes for optimize without models", () => {
  const s = {
    ...initialUnifiedWizardState(),
    goal: "optimize" as const,
    models: [],
  };
  const v = validateUnifiedStep(s, 4);
  assert.equal(v.ok, true);
});

test("validateUnifiedStep step 4 fails for compare without models", () => {
  const s = {
    ...initialUnifiedWizardState(),
    goal: "compare" as const,
    models: [],
  };
  const v = validateUnifiedStep(s, 4);
  assert.equal(v.ok, false);
});

test("SET_GOAL action updates goal in state", () => {
  const s = initialUnifiedWizardState();
  const next = unifiedWizardReducer(s, { type: "SET_GOAL", goal: "optimize" });
  assert.equal(next.goal, "optimize");
});

test("SET_BUDGET action updates budget in state", () => {
  const s = initialUnifiedWizardState();
  const next = unifiedWizardReducer(s, { type: "SET_BUDGET", budget: { usd_cap: 50, max_iters: 20 } });
  assert.equal(next.budget.usd_cap, 50);
  assert.equal(next.budget.max_iters, 20);
});

// ─── T2.1 tests ──────────────────────────────────────────────────────────

test("validateUnifiedStep step 1 fails for agent source with empty spec", () => {
  const s = { ...initialUnifiedWizardState(), source: "agent" as BakeoffSource, agent_spec_json: "" };
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, false);
});

test("validateUnifiedStep step 1 fails for agent source with invalid JSON", () => {
  const s = { ...initialUnifiedWizardState(), source: "agent" as BakeoffSource, agent_spec_json: "not json" };
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, false);
});

test("validateUnifiedStep step 1 fails for agent source with no blocks", () => {
  const s = {
    ...initialUnifiedWizardState(),
    source: "agent" as BakeoffSource,
    agent_spec_json: JSON.stringify({ task_description: "test", blocks: [] }),
  };
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, false);
});

test("validateUnifiedStep step 1 passes for valid agent spec JSON", () => {
  const spec = JSON.stringify({
    task_description: "caption images",
    blocks: [{
      id: "b0", name: "gen", prompt: "you are funny",
      model: "m", max_tokens: 32, temperature: 0.7,
    }],
  });
  const s = { ...initialUnifiedWizardState(), source: "agent" as BakeoffSource, agent_spec_json: spec };
  const v = validateUnifiedStep(s, 1);
  assert.equal(v.ok, true);
});

test("buildLoopRequestFromUnified agent source uses spec_json kind", () => {
  const spec = JSON.stringify({
    task_description: "caption",
    blocks: [{ id: "b0", name: "gen", prompt: "p", model: "m", max_tokens: 32, temperature: 0.7 }],
  });
  const s = {
    ...initialUnifiedWizardState(),
    source: "agent" as BakeoffSource,
    agent_spec_json: spec,
    goal: "optimize" as const,
    budget: { usd_cap: 5, max_iters: 10 },
  };
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const req = (buildLoopRequestFromUnified as any)(s);
  assert.equal(req.source.kind, "spec_json");
  assert.equal((req.source as { kind: string; spec_json_content?: string }).spec_json_content, spec);
});

test("SET_AGENT_SPEC_JSON action updates agent_spec_json", () => {
  const s = initialUnifiedWizardState();
  const next = unifiedWizardReducer(s, { type: "SET_AGENT_SPEC_JSON", value: '{"blocks":[]}' });
  assert.equal(next.agent_spec_json, '{"blocks":[]}');
});

// ── T2.2: agent spec → compare ──────────────────────────────────────────────

test("buildBakeoffRequestFromUnified with source=agent returns agent_spec source", () => {
  const SPEC_JSON = JSON.stringify({
    agent_id: "solo_generic",
    archetype: "solo",
    task_description: "write haiku",
    blocks: [{ id: "b0", name: "gen", prompt: "write", model: "test", max_tokens: 64, temperature: 0.7 }],
    meta: {},
  });
  const s: UnifiedWizardState = {
    ...initialUnifiedWizardState(),
    source: "agent",
    goal: "compare",
    agent_spec_json: SPEC_JSON,
    models: ["openai/gpt-4o-mini"],
  };
  const req = buildBakeoffRequestFromUnified(s);
  assert.equal(req.source, "agent_spec");
  assert.equal((req as { spec_json_content?: string }).spec_json_content, SPEC_JSON);
  assert.deepStrictEqual(req.models, ["openai/gpt-4o-mini"]);
});

test("validateUnifiedStep step 2 passes for compare goal without rubric", () => {
  const s: UnifiedWizardState = {
    ...initialUnifiedWizardState(),
    goal: "compare",
    rubric: { criteria: [] },
  };
  const result = validateUnifiedStep(s, 2);
  assert.equal(result.ok, true);
});

test("validateUnifiedStep step 3 passes for compare goal without calibration", () => {
  const s: UnifiedWizardState = {
    ...initialUnifiedWizardState(),
    goal: "compare",
    calibration: [],
  };
  const result = validateUnifiedStep(s, 3);
  assert.equal(result.ok, true);
});

test("validateUnifiedStep step 4 fails for compare with no models", () => {
  const s: UnifiedWizardState = {
    ...initialUnifiedWizardState(),
    goal: "compare",
    models: [],
  };
  const result = validateUnifiedStep(s, 4);
  assert.equal(result.ok, false);
});
