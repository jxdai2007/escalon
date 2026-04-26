import type { AgentSpec, Block, CallMeta, RunTrace } from "./spec-types.js";
import { callLlm as defaultCallLlm, type Message } from "./llm-client.js";

export type LlmCaller = typeof defaultCallLlm;

function buildPrompt(template: string, ctx: string): Message[] {
  return [{ role: "user", content: template.replace("{input}", ctx) }];
}

async function selfConsistency(
  block: Block,
  ctx: string,
  n: number,
  aggregator: string,
  caller: LlmCaller,
): Promise<[string, CallMeta[]]> {
  const results = await Promise.all(
    Array.from({ length: n }, () =>
      caller(
        block.model,
        buildPrompt(block.prompt, ctx),
        block.max_tokens ?? 1024,
        block.temperature ?? 0.7,
      ),
    ),
  );
  let samples = results.map(([t]) => t);
  const metas = results.map(([, m]) => m);

  if (aggregator === "exact_match") samples = samples.map((s) => s.trim());

  const counts = new Map<string, number>();
  for (const s of samples) counts.set(s, (counts.get(s) ?? 0) + 1);
  const winner = [...counts.entries()].reduce((a, b) => (b[1] > a[1] ? b : a))[0];

  return [winner, metas.map((m, i) => ({ ...m, strategy: "self_consistency", n, aggregator, sample_index: i }))];
}

async function selfRefine(
  block: Block,
  ctx: string,
  maxIters: number,
  caller: LlmCaller,
): Promise<[string, CallMeta[]]> {
  const judgeModel = block.meta?.judge_model ?? block.model;
  let [last, m0] = await caller(
    block.model,
    buildPrompt(block.prompt, ctx),
    block.max_tokens ?? 1024,
    block.temperature ?? 0.0,
  );
  const metas: CallMeta[] = [{ ...m0, strategy: "self_refine", iter: 0 }];

  for (let i = 0; i < maxIters; i++) {
    const reflectPrompt: Message[] = [
      {
        role: "user",
        content:
          `Task: ${block.prompt}\nContext: ${ctx}\nCurrent output:\n${last}\n\n` +
          "Critique the output. If it satisfies the task, reply exactly: ACCEPT. " +
          "Otherwise list specific issues.",
      },
    ];
    const [verdict, mv] = await caller(judgeModel, reflectPrompt, 512, 0.0);
    metas.push({ ...mv, strategy: "self_refine", iter: i, verdict: verdict.slice(0, 200) });
    if (verdict.trim().startsWith("ACCEPT")) break;

    const revisePrompt: Message[] = [
      {
        role: "user",
        content:
          `Task: ${block.prompt}\nContext: ${ctx}\nPrevious output:\n${last}\n` +
          `Critic feedback: ${verdict}\nProduce an improved output.`,
      },
    ];
    let mr: CallMeta;
    [last, mr] = await caller(block.model, revisePrompt, block.max_tokens ?? 1024, block.temperature ?? 0.0);
    metas.push({ ...mr, strategy: "self_refine", iter: i, revise: true });
  }
  return [last, metas];
}

async function runBlock(block: Block, ctx: string, caller: LlmCaller): Promise<[string, CallMeta[]]> {
  const meta = block.meta ?? {};
  if ((meta.self_consistency_n ?? 0) > 1) {
    return selfConsistency(block, ctx, meta.self_consistency_n!, meta.aggregator ?? "majority", caller);
  }
  if ((meta.self_refine_max_iters ?? 0) > 0) {
    return selfRefine(block, ctx, meta.self_refine_max_iters!, caller);
  }
  const [out, m] = await caller(
    block.model,
    buildPrompt(block.prompt, ctx),
    block.max_tokens ?? 1024,
    block.temperature ?? 0.0,
  );
  return [out, [{ ...m, strategy: null }]];
}

export async function run(
  spec: AgentSpec,
  inputText: string,
  caller: LlmCaller = defaultCallLlm,
): Promise<[string, RunTrace]> {
  let ctx = inputText;
  const allMetas: CallMeta[] = [];

  for (const block of spec.blocks) {
    const [out, metas] = await runBlock(block, ctx, caller);
    allMetas.push(...metas);
    ctx = out;
  }

  const trace: RunTrace = {
    agent_id: spec.agent_id,
    turns: allMetas.length,
    tokens_in: allMetas.reduce((s, m) => s + m.tokens_in, 0),
    tokens_out: allMetas.reduce((s, m) => s + m.tokens_out, 0),
    latency_ms: allMetas.reduce((s, m) => s + m.latency_ms, 0),
    steps: allMetas,
  };
  return [ctx, trace];
}
