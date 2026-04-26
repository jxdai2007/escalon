import { strict as assert } from "node:assert";
import { test } from "node:test";

import { chipsFromEvents } from "./PipelineProgress.tsx";
import type { LoopEvent, EventKind } from "@/lib/types";

function evt(kind: EventKind, sequence_id: number, data: Record<string, unknown> = {}): LoopEvent {
  return { kind, sequence_id, ts: new Date(sequence_id * 1000).toISOString(), data };
}

test("chipsFromEvents: empty events yields setup-introspect running", () => {
  const chips = chipsFromEvents([], { halted: false });
  assert.equal(chips.length, 1);
  assert.equal(chips[0].groupKey, "setup");
  assert.equal(chips[0].stepId, "introspect");
  assert.equal(chips[0].state, "running");
});

test("chipsFromEvents: baseline_scored produces 3 done setup chips (introspect+baseline+score)", () => {
  const chips = chipsFromEvents([evt("baseline_scored", 1)], { halted: false });
  const setupDone = chips.filter((c) => c.groupKey === "setup" && c.state === "done");
  assert.ok(setupDone.length >= 3, `expected at least 3 setup-done chips, got ${setupDone.length}`);
});

test("chipsFromEvents: full setup events produce 4 done setup chips", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const setup = chips.filter((c) => c.groupKey === "setup");
  assert.equal(setup.length, 4);
  assert.deepEqual(setup.map((c) => c.stepId), ["introspect", "baseline", "rubric", "score"]);
  assert.deepEqual(setup.map((c) => c.state), ["done", "done", "done", "done"]);
});

test("chipsFromEvents: iteration_start opens new iter group with diagnose running", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
    evt("iteration_start", 3, { iter_n: 1 }),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 1);
  assert.equal(iter1[0].stepId, "diagnose");
  assert.equal(iter1[0].state, "running");
});

test("chipsFromEvents: full iter cycle produces 5 chips ending with score done", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("rubric_evolved", 2),
    evt("iteration_start", 3, { iter_n: 1 }),
    evt("diagnosis_done", 4),
    evt("strategy_picked", 5),
    evt("variant_built", 6),
    evt("variant_scored", 7),
    evt("variant_accepted", 8),
    evt("layer_advanced", 9),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 5);
  assert.deepEqual(iter1.map((c) => c.stepId), ["diagnose", "select", "execute", "compare", "score"]);
  assert.deepEqual(iter1.map((c) => c.state), ["done", "done", "done", "done", "done"]);
});

test("chipsFromEvents: discovery_started within iter keeps select chip running", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
    evt("discovery_started", 4, { query: "chain of verification" }),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const select = chips.find((c) => c.groupKey === "iter:1" && c.stepId === "select");
  assert.ok(select, "expected select chip in iter:1");
  assert.equal(select!.state, "running");
});

test("chipsFromEvents: out-of-order events get sorted by sequence_id", () => {
  const events = [
    evt("layer_advanced", 9),
    evt("iteration_start", 3, { iter_n: 1 }),
    evt("baseline_scored", 1),
    evt("variant_accepted", 8),
    evt("rubric_evolved", 2),
    evt("diagnosis_done", 4),
    evt("strategy_picked", 5),
    evt("variant_built", 6),
    evt("variant_scored", 7),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter1 = chips.filter((c) => c.groupKey === "iter:1");
  assert.equal(iter1.length, 5);
  assert.equal(iter1[iter1.length - 1].state, "done");
});

test("chipsFromEvents: halted=true appends return cap", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
  ];
  const chips = chipsFromEvents(events, { halted: true });
  const returnCap = chips[chips.length - 1];
  assert.equal(returnCap.groupKey, "return");
  assert.equal(returnCap.stepId, "return");
  assert.equal(returnCap.state, "done");
});

test("chipsFromEvents: frozen past run with no events + iters synthesizes full rail", () => {
  const chips = chipsFromEvents([], { halted: true, iters: 3 });
  const setup = chips.filter((c) => c.groupKey === "setup");
  assert.equal(setup.length, 4);
  assert.deepEqual(setup.map((c) => c.stepId), ["introspect", "baseline", "rubric", "score"]);
  assert.ok(setup.every((c) => c.state === "done"), "all setup chips should be done");

  for (const n of [1, 2, 3]) {
    const iter = chips.filter((c) => c.groupKey === `iter:${n}`);
    assert.equal(iter.length, 5, `iter:${n} should have 5 chips`);
    assert.deepEqual(iter.map((c) => c.stepId), ["diagnose", "select", "execute", "compare", "score"]);
    assert.ok(iter.every((c) => c.state === "done"), `iter:${n} chips should all be done`);
  }

  const last = chips[chips.length - 1];
  assert.equal(last.groupKey, "return");
  assert.equal(last.stepId, "return");
  assert.equal(last.state, "done");

  // No running chips — frozen view is fully resolved.
  assert.equal(chips.filter((c) => c.state === "running").length, 0);
});

test("chipsFromEvents: frozen past run without iters degrades to setup-only + return", () => {
  const chips = chipsFromEvents([], { halted: true });
  const setup = chips.filter((c) => c.groupKey === "setup");
  assert.equal(setup.length, 4);
  assert.ok(setup.every((c) => c.state === "done"));
  assert.equal(chips.filter((c) => c.groupKey.startsWith("iter:")).length, 0);
  const last = chips[chips.length - 1];
  assert.equal(last.groupKey, "return");
  assert.equal(last.state, "done");
});

test("chipsFromEvents: frozen past run with iters=0 emits no iter groups", () => {
  const chips = chipsFromEvents([], { halted: true, iters: 0 });
  assert.equal(chips.filter((c) => c.groupKey.startsWith("iter:")).length, 0);
  assert.equal(chips.filter((c) => c.groupKey === "setup" && c.state === "done").length, 4);
});

test("chipsFromEvents: events present + halted still uses event-driven path (no double synthesis)", () => {
  // When events exist we trust them — synthesis only kicks in for an empty event stream.
  const chips = chipsFromEvents(
    [evt("baseline_scored", 1)],
    { halted: true, iters: 5 },
  );
  // Only setup chips that baseline_scored marks done — no iter:1..iter:5 fabricated.
  assert.equal(chips.filter((c) => c.groupKey.startsWith("iter:")).length, 0);
  // Return cap still appended by the existing halted branch.
  const last = chips[chips.length - 1];
  assert.equal(last.groupKey, "return");
});

test("chipsFromEvents: multi-iter — iter:2 starts after layer_advanced + iteration_start", () => {
  const events = [
    evt("baseline_scored", 1),
    evt("iteration_start", 2, { iter_n: 1 }),
    evt("diagnosis_done", 3),
    evt("strategy_picked", 4),
    evt("variant_built", 5),
    evt("variant_scored", 6),
    evt("variant_accepted", 7),
    evt("layer_advanced", 8),
    evt("iteration_start", 9, { iter_n: 2 }),
    evt("diagnosis_done", 10),
  ];
  const chips = chipsFromEvents(events, { halted: false });
  const iter2 = chips.filter((c) => c.groupKey === "iter:2");
  assert.equal(iter2.length, 2);
  assert.deepEqual(iter2.map((c) => c.stepId), ["diagnose", "select"]);
  assert.equal(iter2[0].state, "done");
  assert.equal(iter2[1].state, "running");
});
