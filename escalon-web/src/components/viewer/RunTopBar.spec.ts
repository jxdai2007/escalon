import { strict as assert } from "node:assert";
import { test } from "node:test";

import { pillText, pillVariant, truncateLoopId } from "../../routes/RunViewer.tsx";

test("pillText: loop_running returns the phase string", () => {
  assert.equal(pillText("loop_running", null), "loop_running");
});

test("pillText: loop_done with halt_reason returns the halt_reason", () => {
  assert.equal(pillText("loop_done", "plateau"), "plateau");
  assert.equal(pillText("loop_done", "budget_iter"), "budget_iter");
  assert.equal(pillText("loop_done", "user"), "user");
});

test("pillText: loop_done without halt_reason returns 'done'", () => {
  assert.equal(pillText("loop_done", null), "done");
  assert.equal(pillText("loop_done", undefined), "done");
});

test("pillVariant: loop_running → live (amber)", () => {
  assert.equal(pillVariant("loop_running", null), "live");
});

test("pillVariant: loop_done + plateau → plateau (amber)", () => {
  assert.equal(pillVariant("loop_done", "plateau"), "plateau");
});

test("pillVariant: loop_done + budget_iter → plateau (amber default)", () => {
  assert.equal(pillVariant("loop_done", "budget_iter"), "plateau");
});

test("pillVariant: loop_done + user → halted (slate)", () => {
  assert.equal(pillVariant("loop_done", "user"), "halted");
});

test("pillVariant: loop_done + null halt_reason → complete (mint)", () => {
  assert.equal(pillVariant("loop_done", null), "complete");
});

test("truncateLoopId: short ids returned unchanged", () => {
  assert.equal(truncateLoopId("abc123"), "abc123");
  assert.equal(truncateLoopId("loop-12345"), "loop-12345");
});

test("truncateLoopId: long ids collapsed with ellipsis", () => {
  const long = "loop-0123456789abcdef0123456789";
  const out = truncateLoopId(long);
  assert.ok(out.includes("…"), `expected ellipsis in ${out}`);
  assert.ok(out.length < long.length, "truncation should shorten");
  assert.equal(out, "loop-012…6789");
});
