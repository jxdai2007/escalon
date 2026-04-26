import { strict as assert } from "node:assert";
import { test } from "node:test";

import { shouldShowRunNotFound } from "./RunViewer.tsx";

test("shouldShowRunNotFound: bakeoff present → false", () => {
  assert.equal(
    shouldShowRunNotFound({ error: null, bakeoff: { id: "bk-1" }, loop: null }),
    false,
  );
});

test("shouldShowRunNotFound: loop-only (no bakeoff) → false (the bug case)", () => {
  assert.equal(
    shouldShowRunNotFound({
      error: null,
      bakeoff: null,
      loop: { id: "lp-1", status: "complete" },
    }),
    false,
  );
});

test("shouldShowRunNotFound: both null and no error → true", () => {
  assert.equal(
    shouldShowRunNotFound({ error: null, bakeoff: null, loop: null }),
    true,
  );
});

test("shouldShowRunNotFound: error set → true regardless of bakeoff/loop", () => {
  assert.equal(
    shouldShowRunNotFound({
      error: new Error("boom"),
      bakeoff: { id: "bk-1" },
      loop: { id: "lp-1" },
    }),
    true,
  );
});
