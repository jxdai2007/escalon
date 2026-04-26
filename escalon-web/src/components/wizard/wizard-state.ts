// Pure logic for the Start.tsx wizard. No React imports — everything here is testable
// in isolation via node --test.

import type {
  IntakeInferResponse,
  IntakeRubricCriterion,
  LoopConfig,
  ManualRow,
} from "../../lib/types";
import { DEFAULT_QUALITY_CRITERION_WITH_LEVELS } from "./TaskListInput.parser.ts";

// ──────────────────────────────────────────────────────────────────────────
// Domain types
// ──────────────────────────────────────────────────────────────────────────

export type WizardInput = "intent" | "agent" | "codebase" | "task_list";
export type WizardGoal = "optimize" | "compare" | "both";

export interface CalibrationRow {
  input: string;
  output: string;
  scores: Record<string, number>; // criterion_name -> 1..5
  tier?: "liked" | "disliked" | "intermediate";
}

export interface WizardAdvanced {
  scoring: "hybrid" | "council" | "rubric";
  parallel_k: 1 | 3;
  discovery: "every_nth" | "plateau_only" | "off";
}

export interface WizardBudget {
  usd_cap: number;
  max_iters: number;
  parallel: number;
}

export interface WizardSpec {
  block_prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  task_description: string;
}

export interface WizardRubric {
  criteria: IntakeRubricCriterion[];
}

export interface WizardState {
  step: 0 | 1 | 2 | 3 | 4;
  input: WizardInput;
  goal: WizardGoal;

  // Step 1
  description: string;
  values_text: string;

  // Step 2
  good_examples: string[];
  bad_examples: string[];

  // Step 3 (filled by the infer call + user edits)
  inferring: boolean;
  inferError: string | null;
  spec: WizardSpec | null;
  rubric: WizardRubric | null;
  calibration: CalibrationRow[];

  // Step 4
  input_rows: ManualRow[];
  advanced: WizardAdvanced;
  budget: WizardBudget;
  name: string;

  submitting: boolean;
  submitError: string | null;
}

// ──────────────────────────────────────────────────────────────────────────
// Initial state
// ──────────────────────────────────────────────────────────────────────────

export function initialWizardState(): WizardState {
  return {
    step: 0,
    input: "intent",
    goal: "optimize",
    description: "",
    values_text: "",
    good_examples: [],
    bad_examples: [],
    inferring: false,
    inferError: null,
    spec: null,
    rubric: null,
    calibration: [],
    input_rows: [],
    advanced: { scoring: "hybrid", parallel_k: 3, discovery: "every_nth" },
    budget: { usd_cap: 20, max_iters: 30, parallel: 3 },
    name: "",
    submitting: false,
    submitError: null,
  };
}

// ──────────────────────────────────────────────────────────────────────────
// Reducer
// ──────────────────────────────────────────────────────────────────────────

export type WizardAction =
  | { type: "SET_INPUT_GOAL"; input: WizardInput; goal: WizardGoal }
  | { type: "GOTO_STEP"; step: WizardState["step"] }
  | { type: "SET_DESCRIPTION"; value: string }
  | { type: "SET_VALUES_TEXT"; value: string }
  | { type: "SET_GOOD_EXAMPLES"; value: string[] }
  | { type: "SET_BAD_EXAMPLES"; value: string[] }
  | { type: "INFER_START" }
  | { type: "INFER_SUCCESS"; payload: IntakeInferResponse }
  | { type: "INFER_FAILURE"; reason: string }
  | { type: "SET_RUBRIC"; rubric: WizardRubric }
  | { type: "SET_CALIBRATION"; rows: CalibrationRow[] }
  | { [K in keyof WizardSpec]: { type: "SET_SPEC_FIELD"; key: K; value: WizardSpec[K] } }[keyof WizardSpec]
  | { type: "SET_INPUT_ROWS"; rows: ManualRow[] }
  | { type: "SET_ADVANCED"; advanced: Partial<WizardAdvanced> }
  | { type: "SET_BUDGET"; budget: Partial<WizardBudget> }
  | { type: "SET_NAME"; value: string }
  | { type: "SUBMIT_START" }
  | { type: "SUBMIT_FAILURE"; reason: string };

export function wizardReducer(s: WizardState, a: WizardAction): WizardState {
  switch (a.type) {
    case "SET_INPUT_GOAL":
      return { ...s, input: a.input, goal: a.goal };
    case "GOTO_STEP":
      return { ...s, step: a.step };
    case "SET_DESCRIPTION":
      return { ...s, description: a.value };
    case "SET_VALUES_TEXT":
      return { ...s, values_text: a.value };
    case "SET_GOOD_EXAMPLES":
      return { ...s, good_examples: a.value };
    case "SET_BAD_EXAMPLES":
      return { ...s, bad_examples: a.value };
    case "INFER_START":
      return { ...s, inferring: true, inferError: null };
    case "INFER_SUCCESS": {
      const seeded = seedCalibrationFromInfer(a.payload, s.good_examples, s.bad_examples);
      return {
        ...s,
        inferring: false,
        inferError: null,
        spec: a.payload.spec,
        rubric: { criteria: a.payload.rubric.criteria },
        calibration: seeded,
        // Default loop name from inferred task_description if user hasn't set one.
        name: s.name || a.payload.spec.task_description.slice(0, 60),
      };
    }
    case "INFER_FAILURE":
      return { ...s, inferring: false, inferError: a.reason };
    case "SET_RUBRIC":
      return { ...s, rubric: a.rubric };
    case "SET_CALIBRATION":
      return { ...s, calibration: a.rows };
    case "SET_SPEC_FIELD":
      return s.spec ? { ...s, spec: { ...s.spec, [a.key]: a.value } as WizardSpec } : s;
    case "SET_INPUT_ROWS":
      return { ...s, input_rows: a.rows };
    case "SET_ADVANCED":
      return { ...s, advanced: { ...s.advanced, ...a.advanced } };
    case "SET_BUDGET":
      return { ...s, budget: { ...s.budget, ...a.budget } };
    case "SET_NAME":
      return { ...s, name: a.value };
    case "SUBMIT_START":
      return { ...s, submitting: true, submitError: null };
    case "SUBMIT_FAILURE":
      return { ...s, submitting: false, submitError: a.reason };
    default:
      return s;
  }
}

// ──────────────────────────────────────────────────────────────────────────
// Calibration seeding
// ──────────────────────────────────────────────────────────────────────────

/**
 * Combine the user's good/bad examples (anchored at γ⁵ / γ¹ ⇒ score 5 / 1 across all
 * criteria as a starting point) with LLM-generated intermediate seeds. The user
 * will edit per-criterion scores in Step 3.
 */
function seedCalibrationFromInfer(
  infer: IntakeInferResponse,
  good: string[],
  bad: string[],
): CalibrationRow[] {
  const criteriaNames = infer.rubric.criteria.map((c) => c.name);
  const liked: CalibrationRow[] = good.map((g) => ({
    input: "(user-supplied 'liked' example — paste the input that produced this)",
    output: g,
    scores: Object.fromEntries(criteriaNames.map((n) => [n, 5])),
    tier: "liked",
  }));
  const disliked: CalibrationRow[] = bad.map((b) => ({
    input: "(user-supplied 'disliked' example — paste the input that produced this)",
    output: b,
    scores: Object.fromEntries(criteriaNames.map((n) => [n, 1])),
    tier: "disliked",
  }));
  const intermediates: CalibrationRow[] = (infer.calibration_seed_intermediates ?? []).map(
    (seed) => ({
      input: seed.input,
      output: seed.output,
      scores: { ...(seed.scores ?? Object.fromEntries(criteriaNames.map((n) => [n, 3]))) },
      tier: "intermediate",
    }),
  );
  return [...liked, ...intermediates, ...disliked];
}

// ──────────────────────────────────────────────────────────────────────────
// Helpers
// ──────────────────────────────────────────────────────────────────────────

export function normalizeWeights(criteria: IntakeRubricCriterion[]): IntakeRubricCriterion[] {
  const sum = criteria.reduce((acc, c) => acc + (c.weight || 0), 0);
  if (sum <= 0) return criteria.map((c) => ({ ...c }));
  return criteria.map((c) => ({ ...c, weight: c.weight / sum }));
}

export interface ValidationResult {
  ok: boolean;
  reason?: string;
}

export function validateStep1(s: WizardState): ValidationResult {
  if (s.description.trim().length === 0) {
    return { ok: false, reason: "describe the agent before continuing" };
  }
  return { ok: true };
}

export function validateStep2(s: WizardState): ValidationResult {
  // Step 2 is "encouraged not required" per spec. Always OK.
  void s;
  return { ok: true };
}

export function validateStep3(s: WizardState): ValidationResult {
  const r = s.rubric;
  if (!r || r.criteria.length < 3) {
    return { ok: false, reason: "rubric needs ≥3 criteria" };
  }
  const sum = r.criteria.reduce((acc, c) => acc + (c.weight || 0), 0);
  if (sum <= 0) {
    return { ok: false, reason: "criterion weights must be > 0" };
  }
  if (Math.abs(sum - 1.0) > 0.05) {
    return { ok: false, reason: "criterion weights must sum to ~1.0" };
  }
  if (s.calibration.length < 3) {
    return { ok: false, reason: "add ≥3 calibration rows" };
  }
  return { ok: true };
}

export function validateStep4(s: WizardState): ValidationResult {
  if (!s.spec) return { ok: false, reason: "no inferred spec" };
  if (s.input_rows.length === 0) {
    return { ok: false, reason: "add ≥1 input row" };
  }
  if (s.budget.usd_cap <= 0) return { ok: false, reason: "budget must be > 0" };
  if (s.budget.max_iters <= 0) return { ok: false, reason: "max_iters must be > 0" };
  return { ok: true };
}

// ──────────────────────────────────────────────────────────────────────────
// Submission shaping
// ──────────────────────────────────────────────────────────────────────────

export function buildLoopConfigFromWizard(s: WizardState): LoopConfig {
  if (!s.spec || !s.rubric) {
    throw new Error("buildLoopConfigFromWizard called before infer completed");
  }
  return {
    name: s.name || s.spec.task_description.slice(0, 60),
    agent_archetype: "solo",
    task_description: s.spec.task_description,
    source: {
      kind: "describe",
      description: s.description,
      block_prompt: s.spec.block_prompt,
      model: s.spec.model,
    },
    eval_source: { kind: "manual", rows: s.input_rows },
    strategies: [],
    budget: { ...s.budget },
    rubric: { criteria: normalizeWeights(s.rubric.criteria) },
    style_examples: s.good_examples,
    bad_examples: s.bad_examples,
    values_text: s.values_text || undefined,
    calibration_set: s.calibration.map((c) => ({
      input: c.input,
      output: c.output,
      scores: c.scores,
    })),
  };
}

// ──────────────────────────────────────────────────────────────────────────
// Unified wizard reducer (new — drives /runs/new)
// 4 steps × 3 sources × shared rubric/calibration/models payload.
// ──────────────────────────────────────────────────────────────────────────

import type {
  BakeoffCreateRequestV2,
  BakeoffSource,
  BakeoffTaskInput,
  InferProvenance,
  InferRubricResponse,
  RubricCriterion,
} from "../../lib/types";

export type UnifiedStep = 1 | 2 | 3 | 4;

export interface UnifiedRubric {
  criteria: RubricCriterion[];
}

export interface UnifiedCalibrationRow {
  input: string;
  output: string;
  scores: Record<string, number>;
}

export interface UnifiedWizardState {
  step: UnifiedStep;
  source: BakeoffSource;
  goal: "optimize" | "compare";
  budget: { usd_cap: number; max_iters: number };
  description: string;
  values_text: string;
  repo_url: string;
  repo_path: string;
  tasks: BakeoffTaskInput[];
  agent_spec_json: string;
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

export function initialUnifiedWizardState(
  preset?: { source?: BakeoffSource },
): UnifiedWizardState {
  return {
    step: 1,
    source: preset?.source ?? "task_list",
    goal: "compare",
    budget: { usd_cap: 20, max_iters: 30 },
    description: "",
    values_text: "",
    repo_url: "",
    repo_path: "",
    tasks: [],
    agent_spec_json: "",
    rubric: { criteria: [] },
    calibration: [],
    inferring: false,
    inferError: null,
    inferProvenance: null,
    inferEdited: false,
    models: [],
    evaluator: "rubric",
    submitting: false,
    submitError: null,
  };
}

export type UnifiedAction =
  | { type: "GOTO_STEP"; step: UnifiedStep }
  | { type: "SET_SOURCE"; source: BakeoffSource }
  | { type: "SET_DESCRIPTION"; description: string }
  | { type: "SET_VALUES_TEXT"; values_text: string }
  | { type: "SET_REPO"; repo_url?: string; repo_path?: string }
  | { type: "SET_TASKS"; tasks: BakeoffTaskInput[] }
  | { type: "INFER_START" }
  | { type: "INFER_SUCCESS"; payload: InferRubricResponse }
  | { type: "INFER_FAILURE"; error: string }
  | { type: "RETRY_INFER" }
  | { type: "USE_DEFAULT_RUBRIC" }
  | { type: "MARK_INFER_EDITED" }
  | { type: "SET_RUBRIC_CRITERIA"; criteria: RubricCriterion[] }
  | { type: "SET_CALIBRATION"; calibration: UnifiedCalibrationRow[] }
  | { type: "SET_MODELS"; models: string[] }
  | { type: "SET_EVALUATOR"; evaluator: "rubric" | "council" }
  | { type: "SET_GOAL"; goal: "optimize" | "compare" }
  | { type: "SET_BUDGET"; budget: { usd_cap: number; max_iters: number } }
  | { type: "SET_AGENT_SPEC_JSON"; value: string }
  | { type: "SUBMIT_START" }
  | { type: "SUBMIT_FAILURE"; error: string };

export function unifiedWizardReducer(
  state: UnifiedWizardState,
  action: UnifiedAction,
): UnifiedWizardState {
  switch (action.type) {
    case "GOTO_STEP":
      return { ...state, step: action.step };
    case "SET_SOURCE":
      return { ...state, source: action.source };
    case "SET_DESCRIPTION":
      return { ...state, description: action.description };
    case "SET_VALUES_TEXT":
      return { ...state, values_text: action.values_text };
    case "SET_REPO":
      return {
        ...state,
        repo_url: action.repo_url ?? state.repo_url,
        repo_path: action.repo_path ?? state.repo_path,
      };
    case "SET_TASKS":
      return { ...state, tasks: action.tasks };
    case "INFER_START":
      return { ...state, inferring: true, inferError: null };
    case "RETRY_INFER":
      return {
        ...state,
        rubric: { criteria: [] },
        calibration: [],
        inferring: true,
        inferError: null,
        inferProvenance: null,
        inferEdited: false,
      };
    case "INFER_SUCCESS":
      return {
        ...state,
        step: 2,
        rubric: { criteria: action.payload.rubric.criteria },
        calibration: action.payload.calibration,
        inferring: false,
        inferError: null,
        inferProvenance: {
          task_family: action.payload.task_family,
          family_rationale: action.payload.provenance.family_rationale,
        },
        inferEdited: false,
      };
    case "INFER_FAILURE":
      return {
        ...state,
        rubric: { criteria: [] },
        calibration: [],
        inferring: false,
        inferError: action.error,
        inferProvenance: null,
        inferEdited: false,
      };
    case "USE_DEFAULT_RUBRIC":
      return {
        ...state,
        step: 2,
        rubric: { criteria: [DEFAULT_QUALITY_CRITERION_WITH_LEVELS] },
        calibration: [],
        inferring: false,
        inferProvenance: null,
        inferEdited: false,
      };
    case "MARK_INFER_EDITED":
      return { ...state, inferEdited: true };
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
    case "SET_MODELS":
      return { ...state, models: action.models };
    case "SET_EVALUATOR":
      return { ...state, evaluator: action.evaluator };
    case "SET_GOAL":
      return { ...state, goal: action.goal };
    case "SET_BUDGET":
      return { ...state, budget: action.budget };
    case "SET_AGENT_SPEC_JSON":
      return { ...state, agent_spec_json: action.value };
    case "SUBMIT_START":
      return { ...state, submitting: true, submitError: null };
    case "SUBMIT_FAILURE":
      return { ...state, submitting: false, submitError: action.error };
    default:
      return state;
  }
}

export interface UnifiedValidationResult {
  ok: boolean;
  reason?: string;
  warning?: string;
}

export function validateUnifiedStep(
  s: UnifiedWizardState,
  step: UnifiedStep,
): UnifiedValidationResult {
  if (step === 1) {
    if (s.source === "task_list") {
      const accepted = s.tasks.filter((t) => t.accepted);
      if (accepted.length === 0) return { ok: false, reason: "add ≥ 1 accepted task" };
    }
    if (s.source === "intent" && s.description.trim().length === 0) {
      return { ok: false, reason: "describe what your agent should do" };
    }
    if (s.source === "codebase" && !s.repo_url && !s.repo_path) {
      return { ok: false, reason: "provide repo_url or repo_path" };
    }
    if (s.source === "agent") {
      if (!s.agent_spec_json.trim())
        return { ok: false, reason: "paste an AgentSpec JSON" };
      try {
        const parsed = JSON.parse(s.agent_spec_json);
        if (!Array.isArray(parsed.blocks) || parsed.blocks.length === 0)
          return { ok: false, reason: "spec must have a non-empty blocks array" };
        if (!parsed.task_description?.trim())
          return { ok: false, reason: "spec must have a task_description" };
      } catch {
        return { ok: false, reason: "invalid JSON — check your spec" };
      }
    }
  }
  if (step === 2) {
    if (s.goal !== "compare" && s.rubric.criteria.length === 0) {
      return { ok: false, reason: "rubric needs ≥ 1 criterion" };
    }
  }
  if (step === 3) {
    if (s.goal !== "compare") {
      if (s.calibration.length === 0) {
        return { ok: false, reason: "mark anchor scores on ≥ 1 task" };
      }
      if (s.calibration.length < 2) {
        return { ok: true, warning: "≥ 2 anchors recommended for stable judging" };
      }
    }
  }
  if (step === 4) {
    if (s.goal === "compare" && s.models.length === 0)
      return { ok: false, reason: "select ≥ 1 model" };
  }
  return { ok: true };
}

export function buildBakeoffRequestFromUnified(
  s: UnifiedWizardState,
): BakeoffCreateRequestV2 {
  const base = { models: s.models, evaluator: s.evaluator } as const;
  if (s.source === "agent") {
    return {
      ...base,
      source: "agent_spec" as const,
      spec_json_content: s.agent_spec_json,
    };
  }
  if (s.source === "task_list") {
    return {
      ...base,
      source: "task_list",
      tasks: s.tasks.filter((t) => t.accepted),
    };
  }
  if (s.source === "intent") {
    return {
      ...base,
      source: "intent",
      description: s.description,
      values_text: s.values_text || undefined,
    };
  }
  return {
    ...base,
    source: "codebase",
    repo_url: s.repo_url || undefined,
    repo_path: s.repo_path || undefined,
  };
}

export function buildLoopRequestFromUnified(s: UnifiedWizardState) {
  if ((s.source as string) === "agent") {
    let taskDesc = "";
    try { taskDesc = JSON.parse(s.agent_spec_json ?? "").task_description ?? ""; } catch { /* */ }
    return {
      name: (taskDesc || "spec loop").slice(0, 60),
      agent_archetype: "solo",
      task_description: taskDesc,
      source: { kind: "spec_json" as const, spec_json_content: s.agent_spec_json ?? "" },
      eval_source: { kind: "manual" as const, rows: [] as { input: string }[] },
      strategies: [] as string[],
      budget: s.budget,
      rubric: s.rubric.criteria.length > 0 ? { criteria: s.rubric.criteria } : undefined,
      style_examples: [] as string[],
      calibration_set: s.calibration.map((c) => ({
        input: c.input,
        output: c.output,
        scores: c.scores,
      })),
    };
  }
  // task_list + optimize path (T2.4)
  const tasks = s.tasks.filter((t) => t.accepted);
  const description =
    s.description.trim() || tasks.slice(0, 3).map((t) => t.input).join("; ");
  return {
    name: description.slice(0, 60),
    agent_archetype: "solo",
    task_description: description,
    source: { kind: "describe" as const, description },
    eval_source: {
      kind: "manual" as const,
      rows: tasks.map((t) => ({ input: t.input })),
    },
    strategies: [] as string[],
    budget: s.budget,
    rubric: s.rubric.criteria.length > 0 ? { criteria: s.rubric.criteria } : undefined,
    style_examples: [] as string[],
    calibration_set: s.calibration.map((c) => ({
      input: c.input,
      output: c.output,
      scores: c.scores,
    })),
  };
}
