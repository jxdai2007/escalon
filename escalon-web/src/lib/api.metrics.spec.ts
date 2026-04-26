import { strict as assert } from "node:assert";
import { test } from "node:test";

import type { LoopMetrics } from "./types";

test("getLoopMetrics is present in api object", async () => {
  const { api } = await import("./api");
  assert.equal(typeof api.getLoopMetrics, "function");
});

test("LoopMetrics type has all 12 metric fields", () => {
  // Compile-time type check via assignment — fails tsc if fields missing.
  const m: LoopMetrics = {
    loop_id: "test",
    tokens_in_total: 100,
    tokens_out_total: 50,
    reasoning_tokens_total: 5,
    cost_usd: 0.001,
    latency_ms_p50: 200,
    latency_ms_p95: 400,
    turns_avg: 1.5,
    tool_turns_avg: 0.0,
    n_samples: 3,
    score_ci_low: 0.7,
    score_ci_high: 0.9,
    score_std: 0.05,
  };
  assert.equal(m.n_samples, 3);
  assert.equal(m.tokens_in_total, 100);
});
