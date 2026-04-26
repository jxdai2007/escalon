// Backend data shapes — match exactly with escalon/api/models.py.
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
  cost_usd?: number;
  tokens_total?: number;
  bakeoff_id?: string | null;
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
  // Metric atoms from backend
  tokens_in_total: number | null;
  tokens_out_total: number | null;
  reasoning_tokens_total: number | null;
  cost_usd: number | null;
  latency_ms_p50: number | null;
  latency_ms_p95: number | null;
  turns_avg: number | null;
  tool_turns_avg: number | null;
  n_samples: number | null;
  score_ci_low: number | null;
  score_ci_high: number | null;
  score_std: number | null;
}

export interface CalibrationItem {
  input: string;
  output: string;
  scores: Record<string, number>;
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
    anchors_used?: number[];
    per_criterion_council?: Record<string, number>;
    per_criterion_rubric?: Record<string, number>;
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
  | "loop_paused"
  | "loop_resumed"
  | "rubric_evolved"
  | "rubric_evolution_failed"
  | "rubric_evolution_pending"
  | "rubric_evolution_rejected"
  | "reflection_emitted"
  | "discovery_started"
  | "discovery_finding"
  | "discovery_completed"
  | "strategy_proposed"
  | "selector_thought"
  | "step_budget_exceeded";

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
  bakeoff_id?: string;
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
// Backend: src/escalon/api/intake.py POST /api/intake/infer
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

// ── Phase 11 viewer rail types ────────────────────────────────────

export interface RubricLevel {
  score: 1 | 2 | 3 | 4 | 5;
  label: string;
  example: string;
}

export interface LoopBlock {
  id: string;
}

export interface RubricCriterion {
  name: string;
  description: string;
  weight: number;
  levels?: RubricLevel[];
  rationale?: string;
}

export interface InferRubricRequest {
  source: "describe" | "task_list" | "codebase";
  description?: string;
  values_text?: string;
  tasks?: { input: string; ideal_output: string | null }[];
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

export interface RubricVersion {
  id: string;
  parent_version_id: string | null;
  layer_introduced: number;
  criteria: RubricCriterion[];
  generated_from: string;
  council_drift_summary: Record<string, number> | null;
  created_at: string | null;
}

export interface ReflectionNotePayload {
  iter_n: number;
  summary: string;
  diagnosis_root_cause: string;
  last_pick: { strategy?: string; target?: string; rationale?: string };
  last_delta: number;
  next_hypothesis: string;
  plateau_pressure: number;
  extras: Record<string, unknown>;
}

export interface DiscoveryFindingPayload {
  finding_id: string;
  query: string;
  source_url: string;
  title: string;
  authority_score: number;
  authority_components?: {
    citations?: number;
    venue_tier?: string;
    recency_years?: number;
    has_code?: boolean;
  };
  excerpt?: string;
}

export interface StrategyProposalPayload {
  proposal_id: string;
  name: string;
  description: string;
  source_urls: string[];
  authority_score: number;
  estimated_effort: "atomic" | "composed" | "novel-code";
  pseudocode: string;
  status: "pending" | "auto_injected" | "user_approved" | "rejected";
}

export interface RubricPendingPayload {
  proposed_rubric: { criteria: RubricCriterion[] };
  rationale?: string;
  trigger?: string;
}

export interface RubricEvolvedPayload {
  version_id: string;
  parent_version_id: string | null;
  generated_from: string;
  layer: number;
  diff?: Record<string, unknown>;
}

// New event-kind payloads (Task 6)
export interface SelectorThoughtPayload {
  iter_n: number;
  step: number;        // step within the iter's tool budget (1-10)
  content: string;     // GPT-5.5's free-form text between tool calls
}

export interface StepBudgetExceededPayload {
  iter_n: number;
  steps_used: number;
}

export interface AnchorUsage {
  input: string;
  output: string;
  scores: Record<string, number>;
}

// ── Phase 12 bake-off entry types ─────────────────────────────────

export type BakeoffSource = "codebase" | "task_list" | "intent" | "repo" | "agent" | "agent_spec";

export interface BakeoffTaskInput {
  id: string;
  title: string;
  task_type: string;
  input: string;
  ideal_output: string | null;
  ideal_output_source: "user" | "llm";
  rubric: { criteria: RubricCriterion[] };
  source_files: string[];
  accepted: boolean;
}

export interface BakeoffCreateRequestV2 {
  source: BakeoffSource;
  models: string[];
  evaluator?: string | object;
  // codebase
  repo_url?: string;
  repo_path?: string;
  max_tasks?: number;
  // task_list
  tasks?: BakeoffTaskInput[];
  // intent
  description?: string;
  values_text?: string;
  // agent_spec
  spec_json_content?: string;
}

export interface ExpandTasksRequest {
  description: string;
  values_text?: string | null;
  n?: number | null;
}

export interface ExpandTasksResponse {
  tasks: BakeoffTaskInput[];
}

export type BakeoffStatus =
  | "proposing"
  | "ready"
  | "running"
  | "complete"
  | "halted"
  | "error";

export interface BakeoffResultRow {
  bakeoff_id: string;
  task_id: string;
  model: string;
  score: number;
  per_criterion: Record<string, number>;
  cost_usd: number;
  latency_ms: number;
  output: string;
  eval_metadata: Record<string, unknown>;
  completed_at: string | null;
}

export interface BakeoffSummary {
  id: string;
  created_at: string;
  completed_at: string | null;
  models: string[];
  evaluator: string | object;
  tasks: BakeoffTaskInput[];
  status: BakeoffStatus;
  progress: { completed?: number; total?: number; errored?: number };
  error: string | null;
}

// ── Metric atoms (Tasks 15–19) ────────────────────────────────────

export interface MetricAtom {
  label: string;
  value: number;
  unit?: string;
}

export interface LoopMetrics {
  loop_id: string;
  tokens_in_total: number;
  tokens_out_total: number;
  reasoning_tokens_total: number;
  cost_usd: number;
  latency_ms_p50: number;
  latency_ms_p95: number;
  turns_avg: number;
  tool_turns_avg: number;
  n_samples: number;
  score_ci_low: number;
  score_ci_high: number;
  score_std: number;
  // NEW (Tango)
  baseline_score?: number;
  best_score?: number;
  score_delta?: number;
  n_variants?: number;
  n_iters?: number;
  selector_steps_total?: number;
  selector_tools_called?: Record<string, number>;
  compositions_discovered?: number;
  // Savings vs baseline. Per-sample averages so the comparison is normalized
  // across loops with different eval-batch sizes.
  baseline_tokens_per_sample?: number;
  optimized_tokens_per_sample?: number;
  baseline_turns_avg?: number;
  optimized_turns_avg?: number;
}

export interface BakeoffResultV2 extends BakeoffResultRow {
  tokens_in: number;
  tokens_out: number;
  reasoning_tokens: number;
  model_cost_usd: number;
  cap_hit_pct: number;
  score_per_1k_tok: number;
}
