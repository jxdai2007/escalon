import type {
  BakeoffCreateRequestV2,
  BakeoffTaskInput,
} from "../../lib/types";

export type CompareGoalCell = "intent_compare" | "task_list_compare" | "codebase_compare";

export type CompareEvaluator = "rubric" | "council";

export interface CompareWizardState {
  cell: CompareGoalCell;
  step: 1 | 2 | 3;
  // Step inputs (intent path)
  description: string;
  values_text: string;
  // Step inputs (task_list path) AND LLM-proposed tasks (intent path step 2)
  tasks: BakeoffTaskInput[];
  // Models step (shared)
  models: string[];
  evaluator: CompareEvaluator;
  // Submission state
  submitting: boolean;
  submitError: string | null;
}

export function initialCompareState(): CompareWizardState {
  return {
    cell: "intent_compare",
    step: 1,
    description: "",
    values_text: "",
    tasks: [],
    models: [],
    evaluator: "rubric",
    submitting: false,
    submitError: null,
  };
}

export type CompareAction =
  | { type: "SET_CELL"; cell: CompareGoalCell }
  | { type: "GOTO_STEP"; step: 1 | 2 | 3 }
  | { type: "SET_DESCRIPTION"; value: string }
  | { type: "SET_VALUES"; value: string }
  | { type: "SET_TASKS"; tasks: BakeoffTaskInput[] }
  | { type: "TOGGLE_TASK_ACCEPTED"; id: string }
  | { type: "SET_MODELS"; models: string[] }
  | { type: "SET_EVALUATOR"; evaluator: CompareEvaluator }
  | { type: "SUBMIT_START" }
  | { type: "SUBMIT_FAILURE"; reason: string };

export function compareReducer(s: CompareWizardState, a: CompareAction): CompareWizardState {
  switch (a.type) {
    case "SET_CELL":
      return { ...s, cell: a.cell, step: 1 };
    case "GOTO_STEP":
      return { ...s, step: a.step };
    case "SET_DESCRIPTION":
      return { ...s, description: a.value };
    case "SET_VALUES":
      return { ...s, values_text: a.value };
    case "SET_TASKS":
      return { ...s, tasks: a.tasks };
    case "TOGGLE_TASK_ACCEPTED":
      return {
        ...s,
        tasks: s.tasks.map((t) =>
          t.id === a.id ? { ...t, accepted: !t.accepted } : t,
        ),
      };
    case "SET_MODELS":
      return { ...s, models: a.models };
    case "SET_EVALUATOR":
      return { ...s, evaluator: a.evaluator };
    case "SUBMIT_START":
      return { ...s, submitting: true, submitError: null };
    case "SUBMIT_FAILURE":
      return { ...s, submitting: false, submitError: a.reason };
    default:
      return s;
  }
}

export interface ValidationResult {
  ok: boolean;
  reason?: string;
}

export function validateIntentStep1(s: CompareWizardState): ValidationResult {
  if (s.description.trim().length === 0) return { ok: false, reason: "describe the agent" };
  return { ok: true };
}

export function validateIntentStep2(s: CompareWizardState): ValidationResult {
  if (s.tasks.filter((t) => t.accepted).length === 0) {
    return { ok: false, reason: "accept ≥1 proposed task" };
  }
  return { ok: true };
}

export function validateTaskListStep1(s: CompareWizardState): ValidationResult {
  if (s.tasks.length === 0) return { ok: false, reason: "add ≥1 task" };
  return { ok: true };
}

export function validateModelsStep(s: CompareWizardState): ValidationResult {
  if (s.models.length === 0) return { ok: false, reason: "select ≥1 model" };
  return { ok: true };
}

/** Both T1.2 and T1.4 submit as task_list (T1.2 sends accepted-only). */
export function buildBakeoffRequestForTaskList(s: CompareWizardState): BakeoffCreateRequestV2 {
  return {
    source: "task_list",
    tasks: s.tasks.filter((t) => t.accepted),
    models: s.models,
    evaluator: s.evaluator,
  };
}
