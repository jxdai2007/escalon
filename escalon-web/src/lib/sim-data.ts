// Simulation data for design-iteration routes (/runs/sim, /runs/sim/loop).
// No backend required.

import type { LoopListEntry, LoopEvent } from "./types";

// ── Mock loop list ────────────────────────────────────────────────────────────

export const MOCK_LOOP_LIST: LoopListEntry[] = [
  {
    id: "sim-loop-humor",
    name: "humor-captioner-v3",
    agent_archetype: "solo",
    status: "running",
    baseline_score: 0.42,
    best_score: 0.58,
    delta: 0.16,
    layers: 2,
    iters: 7,
    started_at: new Date(Date.now() - 14 * 60_000).toISOString(),
    halt_reason: null,
    score_by_layer: [0.42, 0.51, 0.58],
    cost_usd: 0.48,
    tokens_total: 142_000,
  },
  {
    id: "sim-loop-coder",
    name: "humaneval-coder-3agent",
    agent_archetype: "multi-agent",
    status: "running",
    baseline_score: 0.55,
    best_score: 0.71,
    delta: 0.16,
    layers: 3,
    iters: 12,
    started_at: new Date(Date.now() - 38 * 60_000).toISOString(),
    halt_reason: null,
    score_by_layer: [0.55, 0.62, 0.67, 0.71],
    cost_usd: 1.24,
    tokens_total: 380_000,
  },
  {
    id: "sim-loop-rag",
    name: "react-rag-hotpot",
    agent_archetype: "tool-heavy",
    status: "plateau",
    baseline_score: 0.31,
    best_score: 0.39,
    delta: 0.08,
    layers: 4,
    iters: 18,
    started_at: new Date(Date.now() - 72 * 60_000).toISOString(),
    halt_reason: null,
    score_by_layer: [0.31, 0.35, 0.37, 0.38, 0.39],
    cost_usd: 2.17,
    tokens_total: 640_000,
  },
];

// ── Mock metrics (for the coder loop viewer) ──────────────────────────────────

export const MOCK_METRICS = {
  loop_id: "sim-loop-coder",
  tokens_in_total: 290_000,
  tokens_out_total: 92_000,
  reasoning_tokens_total: 0,
  cost_usd: 1.24,
  latency_ms_p50: 1840,
  latency_ms_p95: 4_200,
  turns_avg: 3.2,
  tool_turns_avg: 1.1,
  n_samples: 48,
  score_ci_low: 0.687,
  score_ci_high: 0.733,
  score_std: 0.023,
  baseline_score: 0.55,
  best_score: 0.71,
  score_delta: 0.16,
  n_iters: 3,
  n_variants: 7,
  selector_steps_total: 14,
  selector_tools_called: {
    "list_strategies": 5,
    "get_strategy_evidence": 4,
    "veto_strategy": 3,
    "compose": 2,
  },
  compositions_discovered: 1,
  // Savings vs baseline — drives the new "saved" rows in SPEND / SPEED cards
  baseline_tokens_per_sample: 12_400,
  optimized_tokens_per_sample: 7_950,
  baseline_turns_avg: 3.2,
  optimized_turns_avg: 2.0,
};

// Loop list entry shape for the sim — feeds the MetricsBoard fallback chain
// when LoopMetrics fields are missing/zero.
export const MOCK_LOOP_ENTRY = {
  id: "sim-loop-coder",
  agent_archetype: "solo" as const,
  status: "running" as const,
  iters: 3,
  baseline_score: 0.55,
  best_score: 0.71,
  delta: 0.16,
  score_by_layer: [0.55, 0.62, 0.67, 0.71],
  cost_usd: 1.24,
  tokens_total: 382_000,
  started_at: new Date(Date.now() - 480_000).toISOString(),
  bakeoff_id: null,
  halt_reason: null,
};

// ── Mock lineage nodes (for the inline lineage tree) ──────────────────────────

export interface MockNode {
  id: string;
  parentId: string | null;
  label: string;
  score: number;
  delta: number;
  accepted: boolean;
  layer: number;
  active: boolean; // currently being evaluated
}

export const MOCK_LINEAGE_NODES: MockNode[] = [
  { id: "root", parentId: null, label: "baseline · 0.550", score: 0.55, delta: 0, accepted: true, layer: 0, active: false },
  { id: "v1", parentId: "root", label: "prompt-rewrite / coder", score: 0.62, delta: 0.07, accepted: true, layer: 1, active: false },
  { id: "v2", parentId: "v1", label: "self-refine / coder", score: 0.67, delta: 0.05, accepted: true, layer: 2, active: false },
  { id: "v3", parentId: "v2", label: "critic-insert / tester", score: 0.71, delta: 0.04, accepted: true, layer: 3, active: true },
];

// ── Mock event sequence ───────────────────────────────────────────────────────

function ago(ms: number): string {
  return new Date(Date.now() - ms).toISOString();
}

// Historical events (already happened when the sim page loads)
export const MOCK_EVENT_HISTORY: LoopEvent[] = [
  { sequence_id: 1, ts: ago(480_000), kind: "baseline_scored", data: { score: 0.55, n_samples: 16 } },
  { sequence_id: 2, ts: ago(450_000), kind: "iteration_start", data: { iter_n: 1 } },
  { sequence_id: 3, ts: ago(420_000), kind: "diagnosis_done", data: { root_cause: "coder block carries most blame" } },
  { sequence_id: 4, ts: ago(380_000), kind: "strategy_picked", data: { strategy: "prompt_rewrite", target: "coder", rationale: "weak prompt + consistent missed rubric criteria" } },
  { sequence_id: 5, ts: ago(350_000), kind: "variant_built", data: { variant_id: "v1", strategy: "prompt_rewrite" } },
  { sequence_id: 6, ts: ago(320_000), kind: "variant_scored", data: { variant_id: "v1", score: 0.62, delta: 0.07 } },
  { sequence_id: 7, ts: ago(310_000), kind: "variant_accepted", data: { variant_id: "v1", score: 0.62, delta: 0.07 } },
  {
    sequence_id: 8,
    ts: ago(290_000),
    kind: "reflection_emitted",
    data: {
      iter_n: 1,
      summary: "coder block improved on 11/16 examples after prompt rewrite; tester still fails on math-heavy cases",
      diagnosis_root_cause: "prompt vagueness in edge-case handling",
      last_pick: { strategy: "prompt_rewrite", target: "coder", rationale: "weak prompt" },
      last_delta: 0.07,
      next_hypothesis: "tester block needs explicit assertion-style output format",
      plateau_pressure: 0.1,
      extras: {},
    },
  },
  { sequence_id: 9, ts: ago(270_000), kind: "layer_advanced", data: { layer: 1, best_score: 0.62 } },
  { sequence_id: 10, ts: ago(250_000), kind: "iteration_start", data: { iter_n: 2 } },
  { sequence_id: 11, ts: ago(220_000), kind: "discovery_started", data: { query: "self-refinement for code generation agents" } },
  {
    sequence_id: 12,
    ts: ago(200_000),
    kind: "discovery_finding",
    data: {
      finding_id: "f1",
      query: "self-refinement for code generation agents",
      source_url: "https://arxiv.org/abs/2303.17651",
      title: "Self-Refine: Iterative Refinement with Self-Feedback",
      authority_score: 0.84,
      authority_components: { citations: 420, venue_tier: "NeurIPS", recency_years: 2, has_code: true },
      excerpt: "Models improve their own outputs via iterative self-feedback without any supervised data.",
    },
  },
  { sequence_id: 13, ts: ago(180_000), kind: "discovery_completed", data: { query: "self-refinement for code generation agents", n_findings: 1 } },
  {
    sequence_id: 14,
    ts: ago(160_000),
    kind: "strategy_proposed",
    data: {
      proposal_id: "p1",
      name: "self-refine",
      description: "Wrap the coder block in a reflect→revise loop (max 4 iters)",
      source_urls: ["https://arxiv.org/abs/2303.17651"],
      authority_score: 0.84,
      estimated_effort: "atomic",
      pseudocode: "for i in range(4):\n  out = coder(input)\n  fb = critiquer(out)\n  if fb.score >= threshold: break\n  input = fb",
      status: "pending",
    },
  },
  { sequence_id: 15, ts: ago(140_000), kind: "strategy_picked", data: { strategy: "self_refine", target: "coder", rationale: "mediocre first drafts — paper evidence strong" } },
  { sequence_id: 16, ts: ago(110_000), kind: "variant_built", data: { variant_id: "v2", strategy: "self_refine" } },
  { sequence_id: 17, ts: ago(80_000), kind: "variant_scored", data: { variant_id: "v2", score: 0.67, delta: 0.05 } },
  { sequence_id: 18, ts: ago(70_000), kind: "variant_accepted", data: { variant_id: "v2", score: 0.67, delta: 0.05 } },
  { sequence_id: 19, ts: ago(50_000), kind: "layer_advanced", data: { layer: 2, best_score: 0.67 } },
  { sequence_id: 20, ts: ago(40_000), kind: "iteration_start", data: { iter_n: 3 } },
  { sequence_id: 21, ts: ago(30_000), kind: "strategy_picked", data: { strategy: "critic_insert", target: "tester", rationale: "no self-check; high error rate on math edge cases" } },
  { sequence_id: 22, ts: ago(20_000), kind: "variant_built", data: { variant_id: "v3", strategy: "critic_insert" } },
];

// Future events that trickle in every ~4s while the sim is open
export const MOCK_EVENT_FUTURE: Omit<LoopEvent, "ts">[] = [
  { sequence_id: 23, kind: "variant_scored", data: { variant_id: "v3", score: 0.71, delta: 0.04 } },
  { sequence_id: 24, kind: "variant_accepted", data: { variant_id: "v3", score: 0.71, delta: 0.04 } },
  { sequence_id: 25, kind: "layer_advanced", data: { layer: 3, best_score: 0.71 } },
  { sequence_id: 26, kind: "iteration_start", data: { iter_n: 4 } },
  { sequence_id: 27, kind: "diagnosis_done", data: { root_cause: "planner block misses ambiguous specs" } },
  { sequence_id: 28, kind: "strategy_picked", data: { strategy: "context_compress", target: "planner", rationale: "context bloat degrading multi-step reasoning" } },
  { sequence_id: 29, kind: "variant_built", data: { variant_id: "v4", strategy: "context_compress" } },
  { sequence_id: 30, kind: "variant_scored", data: { variant_id: "v4", score: 0.70, delta: -0.01 } },
  { sequence_id: 31, kind: "variant_rejected", data: { variant_id: "v4", score: 0.70, delta: -0.01 } },
  { sequence_id: 32, kind: "strategy_picked", data: { strategy: "prompt_rewrite", target: "planner", rationale: "retry with stronger prompt after compress failure" } },
  { sequence_id: 33, kind: "variant_built", data: { variant_id: "v5", strategy: "prompt_rewrite" } },
  { sequence_id: 34, kind: "variant_scored", data: { variant_id: "v5", score: 0.74, delta: 0.03 } },
  { sequence_id: 35, kind: "variant_accepted", data: { variant_id: "v5", score: 0.74, delta: 0.03 } },
  { sequence_id: 36, kind: "layer_advanced", data: { layer: 4, best_score: 0.74 } },
];

// ── Plateau / eval-change scenario for the redesigned loop viewer ─────────────

import type { LineageInput } from "./lineage-layout";

export interface SimMetaPeriods {
  evaluator: Array<{ from_layer: number; to_layer: number; label: string; kind: "crowd" | "learned" }>;
  rubric: Array<{ from_layer: number; to_layer: number; version: string; label: string }>;
  flags: Array<{ layer: number; kind: "plateau" | "regression" | "paused"; label: string }>;
}

export const MOCK_META_PERIODS: SimMetaPeriods = {
  evaluator: [
    { from_layer: 0, to_layer: 3, label: "crowd-avg baseline", kind: "crowd" },
    { from_layer: 4, to_layer: 999, label: "learned · calibrated to crowd", kind: "learned" },
  ],
  rubric: [
    { from_layer: 0, to_layer: 4, version: "v1", label: "v1 · humaneval (correctness · style · efficiency)" },
    { from_layer: 5, to_layer: 999, version: "v2", label: "v2 · +calibration · +cost-aware" },
  ],
  flags: [
    { layer: 5, kind: "plateau", label: "plateau" },
  ],
};

// Extended lineage nodes — covers L0..L6 with plateau at L5 and run at L6.
export const MOCK_LINEAGE_EXTENDED: LineageInput[] = [
  { id: "P0",  layer: 0, score: 0.55, kind: "root" },
  { id: "U1",  layer: 1, score: 0.62, kind: "spine" },
  { id: "V8",  layer: 1, score: 0.58, kind: "veto" },
  { id: "V9",  layer: 1, score: 0.54, kind: "veto" },
  { id: "U2",  layer: 2, score: 0.67, kind: "spine" },
  { id: "V2",  layer: 2, score: 0.59, kind: "veto" },
  { id: "U3",  layer: 3, score: 0.71, kind: "spine" },
  { id: "V4",  layer: 3, score: 0.65, kind: "veto" },
  { id: "U4",  layer: 4, score: 0.73, kind: "spine" },
  { id: "V11", layer: 4, score: 0.70, kind: "veto" },
  { id: "U5",  layer: 5, score: 0.73, kind: "spine", plateau: true },
  { id: "V13", layer: 5, score: 0.72, kind: "veto" },
  { id: "Q1",  layer: 6, score: null, kind: "run" },
  { id: "V14", layer: 6, score: 0.69, kind: "veto" },
];

// Strategy + target labels keyed by node id.
export const MOCK_LINEAGE_LABELS: Record<string, { strategy?: string; target?: string; rationale?: string }> = {
  "P0": { strategy: "baseline", target: "root agent" },
  "U1": { strategy: "prompt-rewrite", target: "coder", rationale: "weak prompt + consistent missed rubric criteria" },
  "U2": { strategy: "self-refine", target: "coder", rationale: "mediocre first drafts; paper evidence strong" },
  "U3": { strategy: "critic-insert", target: "tester", rationale: "no self-check, high error rate on math edge cases" },
  "U4": { strategy: "context-compress", target: "planner", rationale: "context bloat degrading multi-step reasoning" },
  "U5": { strategy: "self-consistency", target: "coder", rationale: "tied previous best; sample variance not reduced" },
  "Q1": { strategy: "prompt-rewrite", target: "planner" },
};
