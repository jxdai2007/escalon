import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { AgentSpec, Block, RunTrace } from "../src/spec-types.js";

describe("spec-types shapes", () => {
  it("AgentSpec with blocks", () => {
    const spec: AgentSpec = {
      agent_id: "test-agent",
      blocks: [
        {
          model: "anthropic/claude-haiku-4-5-20251001",
          prompt: "Summarize: {input}",
          max_tokens: 512,
          temperature: 0.0,
        },
      ],
    };
    assert.equal(spec.blocks.length, 1);
    assert.equal(spec.agent_id, "test-agent");
  });

  it("Block with meta", () => {
    const block: Block = {
      model: "openai/gpt-4o-mini",
      prompt: "{input}",
      meta: { self_consistency_n: 3, aggregator: "majority" },
    };
    assert.equal(block.meta?.self_consistency_n, 3);
  });

  it("RunTrace structure", () => {
    const trace: RunTrace = {
      agent_id: "x",
      turns: 1,
      tokens_in: 100,
      tokens_out: 50,
      latency_ms: 200,
      steps: [{ tokens_in: 100, tokens_out: 50, latency_ms: 200, strategy: null }],
    };
    assert.equal(trace.steps.length, 1);
    assert.equal(trace.steps[0].strategy, null);
  });
});
