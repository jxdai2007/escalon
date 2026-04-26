import { strict as assert } from "node:assert";
import { test } from "node:test";

import { resolveNodeLabel } from "./LineageDetailPanel";

test("resolveNodeLabel prefers NodeDetail strategy over caller label", () => {
  const out = resolveNodeLabel(
    "iter-7",
    { strategy: "self_refine", target: "block-2", rationale: "reduce hallucination" },
    { strategy: "context_compress", target: "block-1" },
  );
  assert.equal(out.strategy, "self-refine");
  assert.equal(out.target, "block-2");
  assert.equal(out.rationale, "reduce hallucination");
});

test("resolveNodeLabel falls back to caller label when no NodeDetail", () => {
  const out = resolveNodeLabel(
    "iter-3",
    null,
    { strategy: "prompt_rewrite", target: "block-1" },
  );
  assert.equal(out.strategy, "prompt-rewrite");
  assert.equal(out.target, "block-1");
});

test("resolveNodeLabel falls back to raw id when nothing else available", () => {
  const out = resolveNodeLabel("iter-9");
  // strategyDisplay() converts unknown names by replacing underscores with dashes;
  // a raw iter id with no underscores comes through unchanged.
  assert.equal(out.strategy, "iter-9");
  assert.equal(out.target, undefined);
  assert.equal(out.rationale, undefined);
});

test("resolveNodeLabel renders strategy for failed/vetoed nodes too", () => {
  // Vetoed node: caller passes label even though node is rejected — strategy
  // must still resolve, not be hidden behind a pass/fail gate.
  const out = resolveNodeLabel(
    "iter-veto-2",
    { strategy: "critic_insert" },
    { strategy: "critic_insert", target: "block-3" },
  );
  assert.equal(out.strategy, "critic-insert");
  assert.equal(out.target, "block-3");
});
