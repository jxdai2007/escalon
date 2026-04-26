import { strict as assert } from "node:assert";
import { test } from "node:test";

import { parseInputRows } from "./Step4Confirm.parser";

test("parseInputRows splits on newlines, trims, drops empty", () => {
  const text = "  first prompt  \n   \n second \n\nthird";
  assert.deepEqual(parseInputRows(text), [
    { input: "first prompt" },
    { input: "second" },
    { input: "third" },
  ]);
});

test("parseInputRows returns empty list for empty text", () => {
  assert.deepEqual(parseInputRows(""), []);
  assert.deepEqual(parseInputRows("   \n  \n"), []);
});
