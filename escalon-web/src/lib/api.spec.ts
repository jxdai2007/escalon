import { strict as assert } from "node:assert";
import { test } from "node:test";

import { buildInferRequest } from "./api";

test("buildInferRequest trims description and drops empty arrays", () => {
  const out = buildInferRequest({
    description: "  describe an agent  ",
    values_text: "   ",
    good_examples: ["", "  joke 1  ", ""],
    bad_examples: [],
  });
  assert.equal(out.description, "describe an agent");
  assert.equal(out.values_text, null);
  assert.deepEqual(out.good_examples, ["joke 1"]);
  assert.equal(out.bad_examples, null);
});

test("buildInferRequest preserves non-empty values_text", () => {
  const out = buildInferRequest({
    description: "x",
    values_text: " brevity over puns ",
  });
  assert.equal(out.values_text, "brevity over puns");
});

test("buildInferRequest treats undefined fields as null", () => {
  const out = buildInferRequest({ description: "x" });
  assert.equal(out.values_text, null);
  assert.equal(out.good_examples, null);
  assert.equal(out.bad_examples, null);
});
