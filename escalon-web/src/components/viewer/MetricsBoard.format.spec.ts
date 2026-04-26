import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  DASH,
  burnPerIter,
  capFraction,
  fmtMsOrDash,
  fmtTokensOrDash,
  fmtTurnsOrDash,
  fmtUsdOrDash,
  pickPositive,
} from "./MetricsBoard.format";

test("pickPositive returns first positive candidate, else null", () => {
  assert.equal(pickPositive(0, undefined, 5, 10), 5);
  assert.equal(pickPositive(null, 0, undefined), null);
  assert.equal(pickPositive(undefined, undefined), null);
  assert.equal(pickPositive(3.14), 3.14);
});

test("fmtUsdOrDash dashes on null/zero, formats positive", () => {
  assert.equal(fmtUsdOrDash(null), DASH);
  assert.equal(fmtUsdOrDash(undefined), DASH);
  assert.equal(fmtUsdOrDash(0), DASH);
  assert.equal(fmtUsdOrDash(-1), DASH);
  assert.equal(fmtUsdOrDash(1.5), "$1.50");
});

test("fmtTokensOrDash dashes on null/zero, k-suffix on big", () => {
  assert.equal(fmtTokensOrDash(null), DASH);
  assert.equal(fmtTokensOrDash(0), DASH);
  assert.equal(fmtTokensOrDash(500), "500");
  assert.equal(fmtTokensOrDash(1500), "1.5k");
});

test("fmtMsOrDash dashes on null/zero", () => {
  assert.equal(fmtMsOrDash(null), DASH);
  assert.equal(fmtMsOrDash(0), DASH);
  assert.equal(fmtMsOrDash(250), "250ms");
  assert.equal(fmtMsOrDash(2000), "2.0s");
});

test("fmtTurnsOrDash dashes on null/zero, formats with one decimal", () => {
  assert.equal(fmtTurnsOrDash(null), DASH);
  assert.equal(fmtTurnsOrDash(0), DASH);
  assert.equal(fmtTurnsOrDash(1.234), "1.2");
  assert.equal(fmtTurnsOrDash(7), "7.0");
});

test("capFraction returns null when cost missing or cap non-positive", () => {
  assert.equal(capFraction(null, 20), null);
  assert.equal(capFraction(0, 20), null);
  assert.equal(capFraction(5, 0), null);
  assert.equal(capFraction(10, 20), 0.5);
  assert.equal(capFraction(50, 20), 1, "capped at 1");
});

test("burnPerIter requires both positive cost and iters", () => {
  assert.equal(burnPerIter(null, 10), null);
  assert.equal(burnPerIter(10, 0), null);
  assert.equal(burnPerIter(0, 10), null);
  assert.equal(burnPerIter(10, 5), 2);
});
