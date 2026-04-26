// Empty-state copy for ResearchNotesRail. For live runs each section says
// "no X yet" (more may arrive); for halted/past runs we say "no X for this run"
// so the user knows nothing was recorded.

import { strict as assert } from "node:assert";
import { test } from "node:test";

import { noteEmptyCopy } from "./ResearchNotesRail";

test("noteEmptyCopy: live reflections section says 'yet'", () => {
  assert.equal(noteEmptyCopy("reflections", true), "no reflections yet");
});

test("noteEmptyCopy: halted reflections section says 'for this run'", () => {
  assert.equal(noteEmptyCopy("reflections", false), "no reflections for this run");
});

test("noteEmptyCopy: discoveries copy reflects subject", () => {
  assert.equal(noteEmptyCopy("discoveries", true), "no discovery findings yet");
  assert.equal(noteEmptyCopy("discoveries", false), "no discovery findings for this run");
});

test("noteEmptyCopy: proposals copy reflects subject", () => {
  assert.equal(noteEmptyCopy("proposals", true), "no proposals yet");
  assert.equal(noteEmptyCopy("proposals", false), "no proposals for this run");
});
