import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { AgentSpec } from "../src/spec-types.js";
import type { LlmCaller } from "../src/runtime.js";
import { run } from "../src/runtime.js";

const fakeCaller: LlmCaller = async (_model, messages) => {
  const content = (messages[0] as { content: string }).content;
  return [`ECHO:${content}`, { tokens_in: 10, tokens_out: 5, latency_ms: 1, strategy: null }];
};

describe("runtime.run", () => {
  it("single block passes input through prompt template", async () => {
    const spec: AgentSpec = {
      agent_id: "test",
      blocks: [{ model: "anthropic/claude-haiku-4-5-20251001", prompt: "Summarize: {input}" }],
    };
    const [out, trace] = await run(spec, "hello world", fakeCaller);
    assert.ok(out.includes("Summarize: hello world"), `got: ${out}`);
    assert.equal(trace.turns, 1);
    assert.equal(trace.tokens_in, 10);
    assert.equal(trace.tokens_out, 5);
    assert.equal(trace.agent_id, "test");
  });

  it("chained blocks: output of block N feeds block N+1", async () => {
    const spec: AgentSpec = {
      blocks: [
        { model: "anthropic/claude-haiku-4-5-20251001", prompt: "Step1: {input}" },
        { model: "anthropic/claude-haiku-4-5-20251001", prompt: "Step2: {input}" },
      ],
    };
    let callCount = 0;
    const trackingCaller: LlmCaller = async (_model, messages) => {
      callCount++;
      const content = (messages[0] as { content: string }).content;
      return [`ECHO:${content}`, { tokens_in: 10, tokens_out: 5, latency_ms: 1, strategy: null }];
    };
    const [out, trace] = await run(spec, "start", trackingCaller);
    assert.ok(out.includes("Step2:"), `got: ${out}`);
    assert.equal(trace.turns, 2);
    assert.equal(callCount, 2);
  });

  it("trace sums tokens and latency across blocks", async () => {
    const spec: AgentSpec = {
      blocks: [
        { model: "anthropic/claude-haiku-4-5-20251001", prompt: "{input}" },
        { model: "anthropic/claude-haiku-4-5-20251001", prompt: "{input}" },
        { model: "anthropic/claude-haiku-4-5-20251001", prompt: "{input}" },
      ],
    };
    const [, trace] = await run(spec, "x", fakeCaller);
    assert.equal(trace.tokens_in, 30);
    assert.equal(trace.tokens_out, 15);
    assert.equal(trace.latency_ms, 3);
  });

  it("self_consistency runs n parallel calls and majority-votes", async () => {
    const responses = ["A", "B", "A", "A"];
    let idx = 0;
    const multiCaller: LlmCaller = async () => {
      const r = responses[idx++ % responses.length];
      return [r, { tokens_in: 5, tokens_out: 2, latency_ms: 1, strategy: null }];
    };
    const spec: AgentSpec = {
      blocks: [
        {
          model: "anthropic/claude-haiku-4-5-20251001",
          prompt: "{input}",
          meta: { self_consistency_n: 3, aggregator: "majority" },
        },
      ],
    };
    const [out] = await run(spec, "q", multiCaller);
    assert.equal(out, "A");
  });
});
