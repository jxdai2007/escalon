import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  DEFAULT_QUALITY_CRITERION_WITH_LEVELS,
  parseTaskBlob,
} from "./TaskListInput.parser";

test("parseTaskBlob splits on blank lines and trims", () => {
  const text = "  task one  \n\n task two \n\n\ntask three\n";
  const out = parseTaskBlob(text);
  assert.equal(out.length, 3);
  assert.equal(out[0].input, "task one");
  assert.equal(out[1].input, "task two");
  assert.equal(out[2].input, "task three");
});

test("parseTaskBlob assigns sequential ids and shortens long titles", () => {
  const long = "x".repeat(80);
  const out = parseTaskBlob(`first\n\n${long}`);
  assert.equal(out[0].id, "task-1");
  assert.equal(out[1].id, "task-2");
  assert.equal(out[1].title.length, 60);
  assert.equal(out[1].input.length, 80);
});

test("parseTaskBlob returns [] for empty input", () => {
  assert.deepEqual(parseTaskBlob(""), []);
  assert.deepEqual(parseTaskBlob("   \n\n  \n"), []);
});

test("parseTaskBlob always assigns the default quality rubric", () => {
  const out = parseTaskBlob("a\n\nb");
  assert.equal(out[0].rubric.criteria[0].name, "quality");
  assert.equal(out[1].rubric.criteria.length, 1);
});

test("parseTaskBlob seeds each task with the shared default 5-level rubric", () => {
  const out = parseTaskBlob("a\n\nb");

  assert.ok(DEFAULT_QUALITY_CRITERION_WITH_LEVELS.levels);
  assert.equal(DEFAULT_QUALITY_CRITERION_WITH_LEVELS.levels.length, 5);
  assert.equal(out[0].rubric.criteria[0], DEFAULT_QUALITY_CRITERION_WITH_LEVELS);
  assert.equal(out[1].rubric.criteria[0], DEFAULT_QUALITY_CRITERION_WITH_LEVELS);
});

test("parseTaskBlob marks accepted=true and ideal_output_source='user'", () => {
  const out = parseTaskBlob("x");
  assert.equal(out[0].accepted, true);
  assert.equal(out[0].ideal_output_source, "user");
  assert.equal(out[0].ideal_output, null);
});
