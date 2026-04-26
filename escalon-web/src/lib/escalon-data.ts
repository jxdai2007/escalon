// Static catalog data, ported from the prototype's escalon-data.jsx.
// Sourced from src/escalon/{introspect,eval,api}/* — see prototype comments.

import type { Archetype } from "./types";

export interface StrategyInfo {
  glyph: string;
  when_it_helps: string;
  granularity: "block" | "inter-block";
  cost: string;
  description: string;
  paper: string;
  safety: "always" | "conditional";
  forbidden_when?: string[];
}

// Keys are display names (dashes). Backend names use underscores.
export const STRATEGY_CATALOG: Record<string, StrategyInfo> = {
  "prompt-rewrite": {
    glyph: "✎",
    when_it_helps:
      "weak prompt, consistent missed rubric criteria, bad first-draft quality",
    granularity: "block",
    cost: "~20 LLM calls",
    description:
      "Rewrites target block's system prompt conditioned on failure examples. Iterative mode: run, score, rewrite until no gain for 2 iters.",
    paper: "—",
    safety: "always",
  },
  "critic-insert": {
    glyph: "⊕",
    when_it_helps:
      "high error rate, no self-check, hallucinations, no critique loop",
    granularity: "block",
    cost: "~40 LLM calls",
    description:
      "Inserts a critic node downstream of target. Universal safety — no contraindications.",
    paper: "—",
    safety: "always",
  },
  "self-consistency": {
    glyph: "≡",
    when_it_helps:
      "inconsistent outputs across re-runs, task has verifiable or rankable signal",
    granularity: "block",
    cost: "N×baseline cost (N=3)",
    description:
      "Wraps target with N=3 sampling + aggregation (majority vote or LLM-aggregator).",
    paper: "Wang et al. 2022 · arXiv 2203.11171",
    safety: "conditional",
    forbidden_when: ["no_verifiable_signal"],
  },
  "self-refine": {
    glyph: "↻",
    when_it_helps:
      "mediocre first drafts, open-ended creative tasks, improvement with iteration",
    granularity: "block",
    cost: "~3× baseline cost",
    description: "Reflect→revise loop. Max 4 iters.",
    paper: "Madaan et al. 2023 · arXiv 2303.17651",
    safety: "conditional",
    forbidden_when: ["math_reasoning", "pure_verification"],
  },
  "context-compress": {
    glyph: "▣",
    when_it_helps:
      "long-context degradation, retrieved noise, many tool calls",
    granularity: "inter-block",
    cost: "~20 LLM calls",
    description:
      "Abstractive summarization (RECOMP-style) before target block, ~20% length.",
    paper: "Xu et al. 2023 RECOMP · arXiv 2310.04408",
    safety: "conditional",
    forbidden_when: ["multi_hop_reasoning"],
  },
};

export const FORBIDDEN_RULES: Record<string, Record<string, string>> = {
  "self-refine": {
    math_reasoning:
      "Madaan et al. 2023 (2303.17651): 0% improvement on math tasks; 94% of feedback was 'everything looks good' (false positive)",
    pure_verification:
      "Same paper: depends on the feedback LLM detecting errors it couldn't detect on first generation; fails on verifiable-correctness tasks",
  },
  "context-compress": {
    multi_hop_reasoning:
      "Xu et al. 2023 RECOMP (2310.04408): abstractive compression on HotpotQA drops faithfulness from 80-97% to 67%; multi-doc synthesis across hops is unreliable",
  },
  "self-consistency": {
    no_verifiable_signal:
      "Wang et al. 2022 (2203.11171): self-consistency aggregates via majority vote or LLM-aggregation; needs verifiable-ish signal, else aggregating N bad samples gives a bad sample",
  },
  debate: {
    single_block_agent:
      "Du et al. 2023 (2305.14325): debate requires multiple agents to argue; degenerate on solo-LLM",
  },
};

export const FALLBACK_PICKS: Record<Archetype, string[]> = {
  solo: ["self-consistency", "critic-insert", "prompt-rewrite"],
  "multi-agent": ["prompt-rewrite", "prompt-rewrite", "context-compress"],
  "tool-heavy": ["context-compress", "critic-insert", "self-refine"],
  "rag-heavy": ["context-compress", "critic-insert", "self-refine"],
  hybrid: ["prompt-rewrite", "critic-insert", "context-compress"],
};

export interface RubricCriterion {
  name: string;
  weight: number;
  description: string;
}

export interface Rubric {
  name: string;
  criteria: RubricCriterion[];
}

export const RUBRICS: Record<string, Rubric> = {
  humor: {
    name: "humor-newyorker",
    criteria: [
      {
        name: "surprise",
        weight: 1.0,
        description:
          "Does the punchline violate an expectation in a non-obvious way?",
      },
      {
        name: "coherence",
        weight: 1.0,
        description: "Is the twist internally consistent with the setup?",
      },
      {
        name: "novelty",
        weight: 1.2,
        description:
          "Would a reader say 'I haven't heard this before'?",
      },
      {
        name: "economy",
        weight: 0.8,
        description: "Is the joke tight? Does every word earn its place?",
      },
    ],
  },
  coder: {
    name: "humaneval",
    criteria: [
      {
        name: "correctness",
        weight: 3.0,
        description: "Pass@1 on unit tests. Binary 0 or 1 per problem.",
      },
      {
        name: "style",
        weight: 1.0,
        description: "Idiomatic Python? Good variable names?",
      },
      {
        name: "efficiency",
        weight: 0.5,
        description: "Is the solution unnecessarily long or complex?",
      },
    ],
  },
  rag: {
    name: "hotpotqa",
    criteria: [
      {
        name: "exact_match",
        weight: 3.0,
        description:
          "Does the final answer exactly match ground truth (normalized)?",
      },
      {
        name: "reasoning_quality",
        weight: 1.0,
        description: "Does the reasoning trace show clear multi-hop logic?",
      },
      {
        name: "tool_efficiency",
        weight: 0.5,
        description:
          "Number of tool calls relative to minimum needed.",
      },
    ],
  },
};

export interface DemoArchProfile {
  archetype: Archetype;
  num_blocks: number;
  num_tools: number;
  max_context_len: number;
  uses_memory: boolean;
  uses_retrieval: boolean;
  avg_tokens_per_run: number;
  avg_turns: number;
}

export interface FailureMode {
  component: string;
  symptom: string;
  severity: "low" | "medium" | "high";
  evidence: string[];
}

export interface BlockBlame {
  block_id: string;
  rank_share: number;
}

export interface DemoDiagnosis {
  failure_modes: FailureMode[];
  block_blame: BlockBlame[];
  root_cause: string;
}

export interface DemoReferenceAgent {
  id: string;
  name: string;
  archetype: Archetype;
  blocks: string[];
  arch_profile: DemoArchProfile;
  task_description: string;
  dataset: string;
  sample_inputs: string[];
  has_ground_truth: boolean;
  has_multi_hop: boolean;
  diagnosis: DemoDiagnosis;
  rubric_key: keyof typeof RUBRICS;
  baseline_score: number;
  realistic_baseline: number[];
}

export const REFERENCE_AGENTS: Record<string, DemoReferenceAgent> = {
  humor: {
    id: "humor",
    name: "humor-captioner",
    archetype: "solo",
    blocks: ["captioner"],
    arch_profile: {
      archetype: "solo",
      num_blocks: 1,
      num_tools: 0,
      max_context_len: 4096,
      uses_memory: false,
      uses_retrieval: false,
      avg_tokens_per_run: 280,
      avg_turns: 1,
    },
    task_description: "Write a humorous caption for a New Yorker cartoon.",
    dataset: "humor_nyer.jsonl",
    sample_inputs: [
      "[cartoon: two penguins at an ATM, one says...] caption?",
      "[cartoon: cat on a psychiatrist's couch] caption?",
      "[cartoon: dog wearing a tie at a job interview] caption?",
    ],
    has_ground_truth: false,
    has_multi_hop: false,
    diagnosis: {
      failure_modes: [
        {
          component: "captioner",
          symptom: "RF-13 Anchoring bias",
          severity: "medium",
          evidence: ["first-idea fixation"],
        },
        {
          component: "captioner",
          symptom: "RF-08 Evidential insufficiency",
          severity: "low",
          evidence: ["no critique loop"],
        },
      ],
      block_blame: [{ block_id: "captioner", rank_share: 1.0 }],
      root_cause: "single-block agent, no critique or aggregation",
    },
    rubric_key: "humor",
    baseline_score: 0.42,
    realistic_baseline: [0.38, 0.45, 0.41, 0.39, 0.47],
  },
  coder: {
    id: "coder",
    name: "humaneval-coder-3agent",
    archetype: "multi-agent",
    blocks: ["planner", "coder", "tester"],
    arch_profile: {
      archetype: "multi-agent",
      num_blocks: 3,
      num_tools: 1,
      max_context_len: 8192,
      uses_memory: false,
      uses_retrieval: false,
      avg_tokens_per_run: 1850,
      avg_turns: 3,
    },
    task_description:
      "Solve HumanEval programming problems. Plan → code → test.",
    dataset: "humaneval.jsonl",
    sample_inputs: [
      "def has_close_elements(numbers, threshold): ...",
      "def separate_paren_groups(paren_string): ...",
      "def truncate_number(number): ...",
    ],
    has_ground_truth: true,
    has_multi_hop: false,
    diagnosis: {
      failure_modes: [
        {
          component: "coder",
          symptom: "RF-15 Internal contradiction",
          severity: "medium",
          evidence: ["plan vs code mismatch"],
        },
        {
          component: "planner",
          symptom: "RF-13 Anchoring bias",
          severity: "low",
          evidence: ["over-committed early"],
        },
      ],
      block_blame: [
        { block_id: "coder", rank_share: 0.6 },
        { block_id: "planner", rank_share: 0.25 },
        { block_id: "tester", rank_share: 0.15 },
      ],
      root_cause: "coder block carries most blame",
    },
    rubric_key: "coder",
    baseline_score: 0.55,
    realistic_baseline: [0.52, 0.58, 0.54, 0.56, 0.55],
  },
  rag: {
    id: "rag",
    name: "react-rag-hotpot",
    archetype: "tool-heavy",
    blocks: ["react_agent"],
    arch_profile: {
      archetype: "tool-heavy",
      num_blocks: 1,
      num_tools: 7,
      max_context_len: 16384,
      uses_memory: true,
      uses_retrieval: true,
      avg_tokens_per_run: 4200,
      avg_turns: 6,
    },
    task_description:
      "Answer multi-hop questions over Wikipedia using ReAct + search + lookup.",
    dataset: "hotpotqa.jsonl",
    sample_inputs: [
      "Were Scott Derrickson and Ed Wood of the same nationality?",
      "What is the elevation range of Cornish-Windsor Bridge's namesake state's highest point?",
      "Who is older, Annie Morton or Terry Richardson?",
    ],
    has_ground_truth: true,
    has_multi_hop: true,
    diagnosis: {
      failure_modes: [
        {
          component: "retrieval",
          symptom: "RF-01 Fabricated evidence",
          severity: "medium",
          evidence: ["distractor paragraphs"],
        },
        {
          component: "planner",
          symptom: "RF-12 Repetition/stalling",
          severity: "low",
          evidence: ["redundant searches"],
        },
      ],
      block_blame: [{ block_id: "react_agent", rank_share: 1.0 }],
      root_cause: "retrieval noise flooding context",
    },
    rubric_key: "rag",
    baseline_score: 0.31,
    realistic_baseline: [0.28, 0.33, 0.3, 0.32, 0.3],
  },
};

export interface JudgeMember {
  id: string;
  name: string;
  family: string;
  color: string;
}

export const JUDGE_PANEL: JudgeMember[] = [
  { id: "sonnet", name: "claude-sonnet-4-5", family: "anthropic", color: "#d97757" },
  { id: "gemini", name: "gemini-2.5-flash", family: "google", color: "#5eb6ff" },
  { id: "gpt", name: "gpt-4.1-mini", family: "openai", color: "#5ecfb1" },
];

export interface PipelineStep {
  id: string;
  label: string;
  desc: string;
}

export const PIPELINE_STEPS: PipelineStep[] = [
  { id: "introspect", label: "introspect", desc: "classify archetype · extract arch profile" },
  { id: "baseline", label: "baseline", desc: "run agent on eval batch" },
  { id: "rubric", label: "rubric", desc: "AdaRubric generates task-specific criteria" },
  { id: "score", label: "score", desc: "JAF panel + ArenaRL tournament" },
  { id: "diagnose", label: "diagnose", desc: "Architecture-Aware Eval + JudgeFlow blame" },
  { id: "select", label: "★ select", desc: "meta-selector picks 2-3 strategies" },
  { id: "execute", label: "execute", desc: "run strategies in parallel" },
  { id: "compare", label: "compare", desc: "re-score variants · pick winner" },
  { id: "return", label: "return", desc: "improved agent + before/after" },
];

// Step metadata keyed by step id. The chip stream uses this to look up label/desc per chip.
export const STEP_META: Record<string, PipelineStep> = Object.fromEntries(
  PIPELINE_STEPS.map((s) => [s.id, s]),
);

// Trailing cap step when a loop terminates (idempotent — return is already in PIPELINE_STEPS).
STEP_META["return"] = { id: "return", label: "return", desc: "improved agent + before/after" };

export const RF_TAXONOMY: Record<string, string> = {
  "RF-01": "Fabricated evidence",
  "RF-08": "Evidential insufficiency",
  "RF-12": "Repetition / stalling",
  "RF-13": "Anchoring bias",
  "RF-15": "Internal contradiction",
};

export const ARCHETYPE_GLYPH: Record<Archetype, string> = {
  solo: "○",
  "multi-agent": "⊞",
  "tool-heavy": "⌬",
  "rag-heavy": "≡",
  hybrid: "✦",
};

// Term definitions for HelpHint tooltips. Keep terse and technical.
export const GLOSSARY: Record<string, string> = {
  archetype: "agent shape (solo / multi-agent / tool-heavy / rag-heavy / hybrid). determines which optimization strategies are eligible.",
  layer: "depth in the search tree. layer 0 is the baseline; each layer applies one optimization step to nodes from the previous layer.",
  iter: "number of accepted variants in this loop. each iter advances at least one node into the next layer.",
  delta: "rubric score uplift over baseline. positive = improvement, negative = regression.",
  baseline: "rubric score of the unmodified agent on the eval batch. measured once at the start of the loop.",
  best: "highest-scoring variant in the lineage tree so far.",
  blocks: "named segments of an agent (planner, coder, tester, captioner, react_agent). strategies target a single block or the link between two.",
  directive: "user-issued instruction to try a specific strategy on a specific block, overriding the meta-selector.",
  rubric: "task-specific scoring criteria, weighted. produced by AdaRubric and scored by the JAF judge panel.",
  selector: "meta-selector. inspects archetype + diagnosis and picks 2 to 3 strategies most likely to win.",
  veto: "meta-selector rejected this strategy because a forbidden_when condition holds (e.g. self-consistency on no_verifiable_signal tasks).",
  strategy: "method class applied to a block (prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress).",
  panel: "JAF judge-as-fleet panel: 3 LLM judges from different families, scoring each variant on the rubric criteria.",
  plateau: "no positive delta observed for N iters. loop status flips from running to plateau.",
  trend: "score across layers, leftmost = baseline, rightmost = current best. green = uplift, rose = regression.",
  ascent: "current state of the loop: running / plateau / halted / error.",
  rationale: "free-text note that travels with the directive into the lineage. surfaces in node details.",
};
