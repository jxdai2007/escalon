import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  initialWizardState,
  wizardReducer,
  normalizeWeights,
  buildLoopConfigFromWizard,
  validateStep1,
  validateStep2,
  validateStep3,
  validateStep4,
} from "./wizard-state";

test("initialWizardState has step=0 and intent/optimize defaults", () => {
  const s = initialWizardState();
  assert.equal(s.step, 0);
  assert.equal(s.input, "intent");
  assert.equal(s.goal, "optimize");
});

test("SET_DESCRIPTION updates description and validateStep1 passes when non-empty", () => {
  let s = initialWizardState();
  s = wizardReducer(s, { type: "SET_DESCRIPTION", value: "  funny dark humor agent  " });
  assert.equal(s.description, "  funny dark humor agent  ");
  assert.equal(validateStep1(s).ok, true);
});

test("validateStep1 fails when description is whitespace-only", () => {
  let s = initialWizardState();
  s = wizardReducer(s, { type: "SET_DESCRIPTION", value: "   " });
  const v = validateStep1(s);
  assert.equal(v.ok, false);
  assert.match(v.reason ?? "", /describe/i);
});

test("normalizeWeights divides by sum, leaves zeros alone if all zero", () => {
  const c = [
    { name: "a", description: "", weight: 2 },
    { name: "b", description: "", weight: 3 },
  ];
  const out = normalizeWeights(c);
  assert.equal(Math.abs(out[0].weight - 0.4) < 1e-9, true);
  assert.equal(Math.abs(out[1].weight - 0.6) < 1e-9, true);

  const allZero = [
    { name: "x", description: "", weight: 0 },
    { name: "y", description: "", weight: 0 },
  ];
  const out2 = normalizeWeights(allZero);
  assert.equal(out2[0].weight, 0);
  assert.equal(out2[1].weight, 0);
});

test("validateStep3 requires ≥3 calibration rows AND ≥3 criteria AND weight sum ~1", () => {
  let s = initialWizardState();
  s.rubric = {
    criteria: [
      { name: "a", description: "", weight: 0.5 },
      { name: "b", description: "", weight: 0.5 },
    ],
  };
  s.calibration = [];
  let v = validateStep3(s);
  assert.equal(v.ok, false);
  assert.match(v.reason ?? "", /criteria/i);

  s.rubric.criteria.push({ name: "c", description: "", weight: 0.0 });
  s.rubric.criteria = normalizeWeights(s.rubric.criteria);
  for (let i = 0; i < 3; i++) {
    s.calibration.push({ input: `i${i}`, output: `o${i}`, scores: { a: 3, b: 4, c: 2 } });
  }
  v = validateStep3(s);
  assert.equal(v.ok, true);
});

test("validateStep3 fails when all criterion weights are zero", () => {
  const s = initialWizardState();
  s.rubric = {
    criteria: [
      { name: "a", description: "", weight: 0 },
      { name: "b", description: "", weight: 0 },
      { name: "c", description: "", weight: 0 },
    ],
  };
  s.calibration = [
    { input: "i1", output: "o1", scores: { a: 3 } },
    { input: "i2", output: "o2", scores: { a: 3 } },
    { input: "i3", output: "o3", scores: { a: 3 } },
  ];
  const v = validateStep3(s);
  assert.equal(v.ok, false);
  assert.match(v.reason ?? "", /weight/i);
});

test("buildLoopConfigFromWizard produces a LoopConfig the backend accepts", () => {
  const s = initialWizardState();
  s.description = "humor agent";
  s.values_text = "wordplay";
  s.good_examples = ["g1", "g2", "g3"];
  s.bad_examples = ["b1"];
  s.rubric = {
    criteria: [
      { name: "wordplay", description: "x", weight: 0.5 },
      { name: "darkness", description: "y", weight: 0.3 },
      { name: "brevity", description: "z", weight: 0.2 },
    ],
  };
  s.calibration = [
    { input: "i1", output: "o1", scores: { wordplay: 4, darkness: 3, brevity: 5 } },
    { input: "i2", output: "o2", scores: { wordplay: 2, darkness: 4, brevity: 3 } },
    { input: "i3", output: "o3", scores: { wordplay: 5, darkness: 5, brevity: 4 } },
  ];
  s.input_rows = [
    { input: "programmers and coffee" },
    { input: "deadline anxiety" },
  ];
  s.spec = {
    block_prompt: "you are a comedian who [...]",
    model: "openrouter/anthropic/claude-sonnet-4-5",
    max_tokens: 80,
    temperature: 0.8,
    task_description: "write dark humor jokes",
  };
  s.budget = { usd_cap: 20, max_iters: 30, parallel: 3 };
  s.advanced = { scoring: "hybrid", parallel_k: 3, discovery: "every_nth" };
  s.name = "humor v2";

  const cfg = buildLoopConfigFromWizard(s);
  assert.equal(cfg.name, "humor v2");
  assert.equal(cfg.task_description, "write dark humor jokes");
  assert.equal(cfg.source.kind, "describe");
  assert.equal(cfg.eval_source.kind, "manual");
  assert.equal(cfg.eval_source.kind === "manual" && cfg.eval_source.rows.length, 2);
  assert.equal(cfg.style_examples?.length, 3);
  assert.equal(cfg.bad_examples?.length, 1);
  assert.equal(cfg.values_text, "wordplay");
  assert.equal(cfg.calibration_set?.length, 3);
  assert.equal(cfg.budget.usd_cap, 20);
});
