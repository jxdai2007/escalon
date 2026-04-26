// Simulation engine — TS port of app/sim-engine.jsx.
// Drives the 9-step pipeline used by RunSim. No backend required.

import {
  FALLBACK_PICKS,
  FORBIDDEN_RULES,
  JUDGE_PANEL,
  RUBRICS,
  STRATEGY_CATALOG,
  type DemoReferenceAgent,
} from "@/lib/escalon-data";

export interface StrategyPick {
  strategy: string;
  target: string;
  expected_gain: number;
  rationale: string;
  expected_cost: string;
}

export interface SimController {
  cancelled: boolean;
  speed: number;
}

export type SimEvent =
  | { kind: "pipeline_step"; step: string; status: "running" | "done" }
  | { kind: "log"; text: string }
  | { kind: "sample_evaluated"; idx: number; input: string; score: number; output: string }
  | { kind: "rubric_criterion"; criterion: { name: string; weight: number; description: string } }
  | { kind: "judge_vote"; sampleIdx: number; votes: { judge: string; score: number }[] }
  | { kind: "failure_mode"; fm: { component: string; symptom: string; severity: "low" | "medium" | "high"; evidence: string[] } }
  | { kind: "selector_check"; strategy: string; allowed: boolean; reason: string; tag?: string }
  | { kind: "selector_reasoning"; text: string }
  | { kind: "strategy_picked"; pick: StrategyPick }
  | { kind: "strategy_start"; pick: StrategyPick }
  | { kind: "variant_iter"; strategy: string; target: string; iter: number; score: number; prev: number }
  | { kind: "variant_accepted"; strategy: string; score: number; delta: number }
  | { kind: "variant_rejected"; strategy: string; score: number; delta: number; reason: string }
  | { kind: "tournament_result"; strategy: string; score: number; status: string }
  | { kind: "winner"; strategy: string; target: string; final_score: number; delta: number; total_cost: number; total_calls: number }
  | { kind: "no_improvement"; total_cost: number; total_calls: number };

export type StampedSimEvent = SimEvent & { ts: number };

export function infer_task_properties(agent: DemoReferenceAgent): Set<string> {
  const props = new Set<string>();
  const text = (agent.task_description || "").toLowerCase();
  const mathy = ["calculate", "prove", "solve", "equation", "compute", "math"];
  if (mathy.some((k) => text.includes(k)) || text.includes("humaneval")) props.add("math_reasoning");
  if (agent.has_ground_truth || (agent.archetype === "multi-agent" && text.includes("code"))) props.add("pure_verification");
  if (agent.has_multi_hop || text.includes("multi-hop") || text.includes("multiple documents")) props.add("multi_hop_reasoning");
  if (!agent.has_ground_truth && agent.archetype === "solo") props.add("no_verifiable_signal");
  if (agent.arch_profile.num_blocks === 1) props.add("single_block_agent");
  return props;
}

export function validate_pick(strategy: string, props: Set<string>): { allowed: boolean; reason?: string; tag?: string } {
  const rules = FORBIDDEN_RULES[strategy] || {};
  for (const tag of props) {
    if (rules[tag]) return { allowed: false, reason: rules[tag], tag };
  }
  return { allowed: true };
}

export function default_picks(agent: DemoReferenceAgent): StrategyPick[] {
  const props = infer_task_properties(agent);
  const candidates = FALLBACK_PICKS[agent.archetype] || ["prompt-rewrite", "critic-insert"];
  const picks: StrategyPick[] = [];
  const seen = new Set<string>();
  const target = agent.diagnosis.block_blame
    .slice()
    .sort((a, b) => b.rank_share - a.rank_share)[0].block_id;
  for (const name of candidates) {
    if (seen.has(name)) continue;
    const v = validate_pick(name, props);
    if (!v.allowed) continue;
    seen.add(name);
    picks.push({
      strategy: name,
      target,
      expected_gain: 0.10 + Math.random() * 0.08,
      rationale: `Archetype fallback for ${agent.archetype} agent.`,
      expected_cost: STRATEGY_CATALOG[name].cost,
    });
  }
  return picks.slice(0, 3);
}

const SELECTOR_RATIONALES: Record<string, string> = {
  solo:
    "Single-block solo agent with no verifiable signal — sampling-based aggregation is risky. Prioritized critic-insert (universal safety) and prompt-rewrite (~20 calls) on the captioner. Skipped self-consistency: no_verifiable_signal veto. Skipped self-refine: works on creative tasks but solo agents lack a feedback signal beyond the rubric judges.",
  "multi-agent":
    "Coder block carries 60% of blame (RF-15 internal contradiction). Layered prompt-rewrite at the coder block plus a downstream critic-insert. context-compress is safe here (no multi-hop), good for trimming planner→coder context.",
  "tool-heavy":
    "ReAct loop with retrieval noise flooding context. Multi-hop reasoning vetoes context-compress (RECOMP faithfulness drop on HotpotQA). Picked critic-insert on react_agent for fabrication catch + self-refine for iterative answer revision.",
};

function sleep(ms: number): Promise<void> {
  if (ms <= 50) return new Promise((r) => setTimeout(r, ms));
  return new Promise((resolve) => {
    const start = Date.now();
    const tick = () => {
      if (Date.now() - start >= ms) return resolve();
      setTimeout(tick, 50);
    };
    tick();
  });
}

function clamp(x: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, x));
}

function simulateOutput(agent: DemoReferenceAgent, idx: number): string {
  if (agent.id === "humor") {
    const drafts = [
      "—I told you the rates here were ridiculous.",
      "She says I should try mindfulness. I tried it once and didn't like the results.",
      "I have great references—I really stayed.",
      "The receipt prints my entire life story.",
      "It said withdraw, so I left.",
    ];
    return drafts[idx % drafts.length];
  }
  if (agent.id === "coder") {
    return "def has_close_elements(numbers, threshold):\n    return any(abs(a-b) < threshold for i,a in enumerate(numbers) for b in numbers[i+1:])";
  }
  if (agent.id === "rag") {
    const ans = ["yes", "no", "Annie Morton"];
    return `[search] → [lookup] → answer: ${ans[idx % ans.length]}`;
  }
  return "—";
}

export async function* runPipeline(
  agent: DemoReferenceAgent,
  picks: StrategyPick[],
  controller: SimController,
): AsyncGenerator<SimEvent, void, unknown> {
  const props = infer_task_properties(agent);
  const baseline = agent.baseline_score;
  let totalCost = 0;
  let totalCalls = 0;
  const cost = (n: number, dollars: number) => {
    totalCalls += n;
    totalCost += dollars;
  };

  yield { kind: "pipeline_step", step: "introspect", status: "running" };
  await sleep(controller.speed * 350);
  yield { kind: "log", text: `archetype=${agent.archetype} · blocks=${agent.arch_profile.num_blocks} · tools=${agent.arch_profile.num_tools}` };
  yield { kind: "pipeline_step", step: "introspect", status: "done" };

  yield { kind: "pipeline_step", step: "baseline", status: "running" };
  for (let i = 0; i < 5; i++) {
    if (controller.cancelled) return;
    await sleep(controller.speed * 600);
    const score = agent.realistic_baseline[i] ?? baseline + (Math.random() - 0.5) * 0.08;
    cost(agent.arch_profile.avg_turns, 0.012);
    yield {
      kind: "sample_evaluated",
      idx: i,
      input: agent.sample_inputs[i % agent.sample_inputs.length],
      score,
      output: simulateOutput(agent, i),
    };
  }
  yield { kind: "log", text: `baseline mean = ${baseline.toFixed(3)} · n=5` };
  yield { kind: "pipeline_step", step: "baseline", status: "done" };

  yield { kind: "pipeline_step", step: "rubric", status: "running" };
  await sleep(controller.speed * 450);
  const rubric = RUBRICS[agent.rubric_key];
  for (const c of rubric.criteria) {
    if (controller.cancelled) return;
    yield { kind: "rubric_criterion", criterion: c };
    await sleep(controller.speed * 180);
  }
  yield { kind: "pipeline_step", step: "rubric", status: "done" };

  yield { kind: "pipeline_step", step: "score", status: "running" };
  for (let i = 0; i < 3; i++) {
    if (controller.cancelled) return;
    await sleep(controller.speed * 450);
    const votes = JUDGE_PANEL.map((j) => ({
      judge: j.id,
      score: clamp(baseline + (Math.random() - 0.5) * 0.18, 0.05, 0.95),
    }));
    cost(JUDGE_PANEL.length, 0.008);
    yield { kind: "judge_vote", sampleIdx: i, votes };
    const max = Math.max(...votes.map((v) => v.score));
    const min = Math.min(...votes.map((v) => v.score));
    if (max - min > 0.20) {
      yield { kind: "log", text: `judge panel split on sample ${i + 1} · Δ=${(max - min).toFixed(2)}` };
    }
  }
  yield { kind: "pipeline_step", step: "score", status: "done" };

  yield { kind: "pipeline_step", step: "diagnose", status: "running" };
  await sleep(controller.speed * 500);
  for (const fm of agent.diagnosis.failure_modes) {
    if (controller.cancelled) return;
    yield { kind: "failure_mode", fm };
    await sleep(controller.speed * 220);
  }
  yield { kind: "log", text: `root cause: ${agent.diagnosis.root_cause}` };
  yield { kind: "pipeline_step", step: "diagnose", status: "done" };

  yield { kind: "pipeline_step", step: "select", status: "running" };
  await sleep(controller.speed * 400);
  yield { kind: "log", text: `task properties: {${[...props].join(", ")}}` };
  for (const [name] of Object.entries(STRATEGY_CATALOG)) {
    if (controller.cancelled) return;
    const v = validate_pick(name, props);
    yield {
      kind: "selector_check",
      strategy: name,
      allowed: v.allowed,
      reason: v.reason || "ok — no contraindication",
      tag: v.tag,
    };
    await sleep(controller.speed * 180);
  }
  await sleep(controller.speed * 400);
  yield { kind: "selector_reasoning", text: SELECTOR_RATIONALES[agent.archetype] || "Strategy picked from archetype fallback." };
  cost(1, 0.05);
  for (const p of picks) {
    yield { kind: "strategy_picked", pick: p };
    await sleep(controller.speed * 180);
  }
  yield { kind: "pipeline_step", step: "select", status: "done" };

  yield { kind: "pipeline_step", step: "execute", status: "running" };
  type V = { pick: StrategyPick; iter: number; score: number; history: number[]; status: string };
  const variants: V[] = picks.map((p) => ({ pick: p, iter: 0, score: baseline, history: [baseline], status: "running" }));
  const ITERS = 5;
  const TARGET_GAIN: Record<string, number> = {
    "prompt-rewrite": 0.14,
    "critic-insert": 0.09,
    "self-consistency": 0.11,
    "self-refine": 0.06,
    "context-compress": 0.04,
  };
  for (const v of variants) yield { kind: "strategy_start", pick: v.pick };
  for (let iter = 1; iter <= ITERS; iter++) {
    if (controller.cancelled) return;
    await sleep(controller.speed * 480);
    for (const v of variants) {
      if (v.status !== "running") continue;
      const target = baseline + (TARGET_GAIN[v.pick.strategy] ?? 0.08);
      const t = iter / ITERS;
      const noise = (Math.random() - 0.5) * 0.025;
      const next = clamp(baseline + (target - baseline) * Math.pow(t, 0.6) + noise, 0.05, 0.95);
      v.iter = iter;
      v.score = +next.toFixed(3);
      v.history.push(v.score);
      cost(agent.arch_profile.avg_turns * 1.5, 0.018);
      yield {
        kind: "variant_iter",
        strategy: v.pick.strategy,
        target: v.pick.target,
        iter,
        score: v.score,
        prev: v.history[v.history.length - 2],
      };
    }
  }
  for (const v of variants) {
    if (controller.cancelled) return;
    await sleep(controller.speed * 320);
    const delta = +(v.score - baseline).toFixed(3);
    if (delta > 0.02) {
      v.status = "accepted";
      yield { kind: "variant_accepted", strategy: v.pick.strategy, score: v.score, delta };
    } else if (delta < -0.01) {
      v.status = "rejected";
      yield { kind: "variant_rejected", strategy: v.pick.strategy, score: v.score, delta, reason: "regressed below baseline" };
    } else {
      v.status = "rejected";
      yield { kind: "variant_rejected", strategy: v.pick.strategy, score: v.score, delta, reason: "no significant gain" };
    }
  }
  yield { kind: "pipeline_step", step: "execute", status: "done" };

  yield { kind: "pipeline_step", step: "compare", status: "running" };
  await sleep(controller.speed * 600);
  const accepted = variants.filter((v) => v.status === "accepted");
  const winner = accepted.length ? accepted.reduce((a, b) => (b.score > a.score ? b : a)) : null;
  for (const v of variants) {
    yield { kind: "tournament_result", strategy: v.pick.strategy, score: v.score, status: v.status };
    await sleep(controller.speed * 180);
  }
  yield { kind: "pipeline_step", step: "compare", status: "done" };

  yield { kind: "pipeline_step", step: "return", status: "running" };
  await sleep(controller.speed * 400);
  if (winner) {
    yield {
      kind: "winner",
      strategy: winner.pick.strategy,
      target: winner.pick.target,
      final_score: winner.score,
      delta: +(winner.score - baseline).toFixed(3),
      total_cost: totalCost,
      total_calls: totalCalls,
    };
  } else {
    yield { kind: "no_improvement", total_cost: totalCost, total_calls: totalCalls };
  }
  yield { kind: "pipeline_step", step: "return", status: "done" };
}
