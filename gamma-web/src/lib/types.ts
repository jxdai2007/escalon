// Backend data shapes — match exactly with gamma/api/models.py.
// Server returns snake_case; frontend uses snake_case verbatim.

export type Archetype =
  | "solo"
  | "multi-agent"
  | "tool-heavy"
  | "rag-heavy"
  | "hybrid";

export type LoopStatus = "running" | "plateau" | "halted" | "error";

export interface LoopListEntry {
  id: string;
  name: string | null;
  agent_archetype: Archetype;
  status: LoopStatus;
  baseline_score: number;
  best_score: number;
  delta: number;
  layers: number;
  iters: number;
  started_at: string; // ISO
  halt_reason: string | null;
  score_by_layer: number[];
}

export type NodeSource = "auto" | "user" | "root";

export interface LineageNode {
  id: string;
  parent_id: string | null;
  score: number;
  delta_from_parent: number;
  strategy: string;
  target: string;
  rationale: string;
  source: NodeSource;
  failure_reason: string | null;
  accepted: boolean;
  layer: number;
  per_criterion_scores: Record<string, number>;
}

export interface NodeDetail extends LineageNode {
  diff?: string | null;
  worst_traces?: WorstTrace[];
  eval_metadata?: {
    council?: {
      n_returned: number;
      n_intended: number;
      mean: number;
      median: number;
      std: number;
      p10: number;
      p90: number;
      consensus: boolean;
      outliers: { model: string; persona: string; score: number; justification: string; delta_from_median: number }[];
      per_model_means: Record<string, number>;
      per_persona_means: Record<string, number>;
      seats: { model: string; persona: string; score: number; justification: string }[];
    };
    [key: string]: unknown;
  };
}

export interface WorstTrace {
  input: string;
  output: string;
  score: number;
  reason?: string;
}

export type EventKind =
  | "baseline_scored"
  | "iteration_start"
  | "diagnosis_done"
  | "strategy_picked"
  | "variant_built"
  | "variant_build_failed"
  | "variant_scored"
  | "variant_accepted"
  | "variant_rejected"
  | "layer_advanced"
  | "user_directive"
  | "failure_logged"
  | "evaluator_degraded"
  | "regression_detected"
  | "loop_paused";

export interface LoopEvent {
  sequence_id: number;
  ts: string; // ISO
  kind: EventKind;
  data: Record<string, unknown>;
}

export interface ReferenceAgent {
  id: string;
  name: string;
  archetype: Archetype;
  blocks: string[];
  task_description: string;
  dataset: string;
  baseline_score: number;
  has_ground_truth: boolean;
  has_multi_hop: boolean;
}

export interface DatasetMatch {
  dataset_id: string;
  name: string;
  description: string;
  size: number;
  similarity: number; // 0..1
  has_ground_truth: boolean;
  example_input: string;
  example_output: string;
}

export interface LoopConfig {
  name: string;
  agent_archetype: Archetype;
  task_description: string;
  source: AgentSource;
  eval_source: EvalSource;
  strategies: string[];
  budget: {
    usd_cap: number;
    max_iters: number;
    parallel: number;
  };
  rubric?: {
    criteria: { name: string; description: string; weight: number }[];
  };
  models?: {
    executor: string;
    judge: string;
    mutator: string;
  };
  style_examples?: string[];
  bad_examples?: string[];
  values_text?: string;
  calibration_set?: { input: string; output: string; scores: Record<string, number> }[];
}

export type AgentSource =
  | { kind: "reference"; agent_id: string }
  | { kind: "code"; code: string }
  | { kind: "describe"; description: string; block_prompt?: string; model?: string };

export type EvalSource =
  | { kind: "dataset"; dataset_id: string }
  | { kind: "manual"; rows: ManualRow[] };

export interface ManualRow {
  input: string;
  expected?: string;
}

export interface LoopResult {
  loop_id: string;
  cost_spent_usd: number;
  cost_cap_usd: number;
  total_calls: number;
  best_score: number;
  baseline_score: number;
}

export interface DirectiveSubmit {
  kind: "try_strategy" | "halt_branch" | "force_target";
  strategy?: string;
  target?: string;
  nl_instruction?: string;
}

// Display-name map: backend uses underscores, UI renders dashes.
export const STRATEGY_DISPLAY: Record<string, string> = {
  prompt_rewrite: "prompt-rewrite",
  critic_insert: "critic-insert",
  self_consistency: "self-consistency",
  self_refine: "self-refine",
  context_compress: "context-compress",
};

export const STRATEGY_FROM_DISPLAY: Record<string, string> = Object.fromEntries(
  Object.entries(STRATEGY_DISPLAY).map(([k, v]) => [v, k]),
);

export function strategyDisplay(name: string): string {
  return STRATEGY_DISPLAY[name] ?? name.replace(/_/g, "-");
}

export function strategyBackend(name: string): string {
  return STRATEGY_FROM_DISPLAY[name] ?? name.replace(/-/g, "_");
}

// ──────────────────────────────────────────────────────────────────────────
// Intake (combined spec + rubric inference) — used by the Start.tsx wizard
// Backend: src/gamma/api/intake.py POST /api/intake/infer
// ──────────────────────────────────────────────────────────────────────────

export interface IntakeInferRequest {
  description: string;
  values_text?: string | null;
  good_examples?: string[] | null;
  bad_examples?: string[] | null;
}

export interface IntakeRubricCriterion {
  name: string;
  description: string;
  weight: number;
}

export interface IntakeInferredSpec {
  block_prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  task_description: string;
}

export interface IntakeCalibrationSeed {
  input: string;
  output: string;
  scores?: Record<string, number>;
  tier?: "liked" | "disliked" | "intermediate";
}

export interface IntakeInferResponse {
  spec: IntakeInferredSpec;
  rubric: { criteria: IntakeRubricCriterion[] };
  calibration_seed_intermediates: IntakeCalibrationSeed[];
  warnings: string[];
}
