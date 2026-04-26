export interface BlockMeta {
  self_consistency_n?: number;
  self_refine_max_iters?: number;
  aggregator?: "majority" | "exact_match" | "llm_vote";
  judge_model?: string;
}

export interface Block {
  model: string;
  prompt: string;
  max_tokens?: number;
  temperature?: number;
  meta?: BlockMeta;
}

export interface AgentSpec {
  agent_id?: string;
  blocks: Block[];
}

export interface CallMeta {
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
  strategy: string | null;
  [key: string]: unknown;
}

export interface RunTrace {
  agent_id?: string;
  turns: number;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
  steps: CallMeta[];
}
