/**
 * TypeScript types mirroring backend pydantic models.
 * Hand-maintained — keep in sync with src/gamma/api/models.py + gamma/loop/*.py.
 */

export type Archetype =
  | "solo"
  | "multi-agent"
  | "tool-heavy"
  | "rag-heavy"
  | "hybrid";

export interface Block {
  id: string;
  name: string;
  prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  meta: Record<string, unknown>;
}

export interface AgentSpec {
  agent_id: string;
  archetype: Archetype;
  task_description: string;
  blocks: Block[];
  tools: string[];
  meta: Record<string, unknown>;
}

export interface AgentVersion {
  id: string;
  spec: AgentSpec;
  score: number;
  layer: number;
  arch_profile: Record<string, unknown> | null;
}

export interface Budget {
  max_iterations: number | null;
  max_cost_usd: number | null;
  max_wall_seconds: number | null;
  plateau_patience: number | null;
}

export interface LoopConfig {
  agent: AgentVersion;
  eval_batch: Array<Record<string, unknown>>;
  rubric: {
    criteria: Array<{ name: string; description: string; weight: number }>;
  };
  strategy_library: string[];
  mode: "one_shot" | "continuous";
  budget: Budget;
  accept_threshold?: number;
}

export interface LineageNode {
  id: string;
  parent_id: string | null;
  score: number;
  delta_from_parent: number;
  strategy: string;
  target: string;
  rationale: string;
  source: "auto" | "user" | "root";
  failure_reason: string | null;
  accepted: boolean;
  layer: number;
  per_criterion_scores: Record<string, number>;
  diff_from_parent?: Record<string, unknown>;
}

export interface LineageTree {
  loop_id: string;
  nodes: LineageNode[];
}

export interface NodeDetail extends LineageNode {
  diff_from_parent: Record<string, unknown>;
  worst_traces: Array<{
    input: Record<string, unknown>;
    output: string | null;
    rubric_score: number | null;
  }>;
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
  ts: string;
  kind: EventKind;
  data: Record<string, unknown>;
}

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
  started_at: string;
  halt_reason: string | null;
  score_by_layer: number[];
}

export interface ReferenceAgent {
  agent_id: string;
  archetype: Archetype;
  task_description: string;
  default_eval_batch: Array<Record<string, unknown>>;
}

export interface DatasetMatch {
  dataset_id: string;
  name: string;
  source: string;
  n_samples: number;
  confidence: number;
}

export interface UserDirective {
  id?: string;
  kind: "try_strategy" | "retry_node" | "custom_strategy" | "halt";
  strategy?: string | null;
  target?: string | null;
  from_node?: string | null;
  custom_code?: string | null;
  nl_instruction?: string | null;
}
