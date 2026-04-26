import { strict as assert } from "node:assert";
import { test } from "node:test";

import { fmtMs, fmtPct, fmtScore, fmtTokens, fmtUsd } from "./MetricsBanner.format";

test("fmtPct formats fraction as percentage", () => {
  assert.equal(fmtPct(0.123), "12.3%");
  assert.equal(fmtPct(1.0), "100.0%");
});

test("fmtTokens formats large numbers with k/M suffix", () => {
  assert.equal(fmtTokens(500), "500");
  assert.equal(fmtTokens(1500), "1.5k");
  assert.equal(fmtTokens(2_000_000), "2.0M");
});

test("fmtUsd formats USD amounts", () => {
  assert.equal(fmtUsd(0), "$0.00");
  assert.equal(fmtUsd(0.0012), "$0.0012");
  assert.equal(fmtUsd(1.5), "$1.50");
});

test("fmtMs formats milliseconds with s suffix when large", () => {
  assert.equal(fmtMs(250), "250ms");
  assert.equal(fmtMs(2000), "2.0s");
});

test("fmtScore formats score to 3 decimal places", () => {
  assert.equal(fmtScore(0.876543), "0.877");
});
