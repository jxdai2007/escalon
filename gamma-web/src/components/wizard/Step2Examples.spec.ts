import { strict as assert } from "node:assert";
import { test } from "node:test";

import { parseBlankSeparated } from "./Step2Examples.parser";

test("parseBlankSeparated splits on blank lines and trims", () => {
  const text = "  first one  \n\n  second  \n\n\nthird\n";
  assert.deepEqual(parseBlankSeparated(text), ["first one", "second", "third"]);
});

test("parseBlankSeparated returns empty array for empty input", () => {
  assert.deepEqual(parseBlankSeparated(""), []);
  assert.deepEqual(parseBlankSeparated("\n\n  \n"), []);
});

test("parseBlankSeparated treats single newlines as part of the same item", () => {
  const text = "line one\nstill line one\n\nnew item";
  assert.deepEqual(parseBlankSeparated(text), ["line one\nstill line one", "new item"]);
});
