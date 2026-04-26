import { strict as assert } from "node:assert";
import { test } from "node:test";
import { derivePhase } from "./runs-phase.ts";

test("derivePhase: bakeoff_running when bakeoff is running and no loop", () => {
  assert.equal(derivePhase({ status: "running" } as any, null), "bakeoff_running");
  assert.equal(derivePhase({ status: "proposing" } as any, null), "bakeoff_running");
  assert.equal(derivePhase({ status: "ready" } as any, null), "bakeoff_running");
});

test("derivePhase: bakeoff_done when bakeoff complete and no loop yet", () => {
  assert.equal(derivePhase({ status: "complete" } as any, null), "bakeoff_done");
});

test("derivePhase: loop_running when loop in flight regardless of bakeoff", () => {
  assert.equal(derivePhase({ status: "complete" } as any, { status: "running" } as any), "loop_running");
  assert.equal(derivePhase({ status: "complete" } as any, { status: "plateau" } as any), "loop_running");
});

test("derivePhase: halted when loop terminal halted/error", () => {
  assert.equal(derivePhase({ status: "complete" } as any, { status: "halted" } as any), "halted");
  assert.equal(derivePhase({ status: "complete" } as any, { status: "error" } as any), "halted");
});

test("derivePhase: halted when bakeoff halted at any point", () => {
  assert.equal(derivePhase({ status: "halted" } as any, null), "halted");
  assert.equal(derivePhase({ status: "halted" } as any, { status: "running" } as any), "halted");
});

test("derivePhase: bakeoff error treated as halted", () => {
  assert.equal(derivePhase({ status: "error" } as any, null), "halted");
});
