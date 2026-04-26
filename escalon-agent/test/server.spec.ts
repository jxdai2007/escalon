import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { AgentSpec } from "../src/spec-types.js";

// Test that server module exports startServer and it is a function
describe("server module", () => {
  it("exports startServer function", async () => {
    const mod = await import("../src/server.js");
    assert.equal(typeof mod.startServer, "function");
  });
});

// Test the run function used by the server (via runtime)
describe("server integration shape", () => {
  it("run returns [string, RunTrace] that server would wrap", async () => {
    const { run } = await import("../src/runtime.js");
    const spec: AgentSpec = {
      agent_id: "srv-test",
      blocks: [{ model: "anthropic/claude-haiku-4-5-20251001", prompt: "{input}" }],
    };
    const fakeCaller = async () =>
      ["response text", { tokens_in: 5, tokens_out: 3, latency_ms: 2, strategy: null }] as const;

    const [output, trace] = await run(spec, "test input", fakeCaller);
    assert.equal(typeof output, "string");
    assert.equal(trace.agent_id, "srv-test");
    assert.equal(typeof trace.turns, "number");
  });
});
