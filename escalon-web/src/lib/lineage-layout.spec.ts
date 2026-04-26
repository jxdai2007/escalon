import { strict as assert } from "node:assert";
import { test } from "node:test";
import { computeScoreYMap } from "./lineage-layout.ts";

test("computeScoreYMap: empty input returns empty map", () => {
  const map = computeScoreYMap([], { topY: 80, gap: 50 });
  assert.deepEqual(map, {});
});

test("computeScoreYMap: single score sits at topY", () => {
  const map = computeScoreYMap([0.7], { topY: 80, gap: 50 });
  assert.equal(map[0.7], 80);
});

test("computeScoreYMap: multiple scores monotonic descending in y as score decreases", () => {
  const map = computeScoreYMap([0.55, 0.71, 0.62], { topY: 80, gap: 50 });
  assert.equal(map[0.71], 80);
  assert.equal(map[0.62], 130);
  assert.equal(map[0.55], 180);
});

test("computeScoreYMap: ties produce a single y value (plateau invariant)", () => {
  const map = computeScoreYMap([0.73, 0.73, 0.62, 0.73], { topY: 80, gap: 50 });
  assert.equal(map[0.73], 80);
  assert.equal(map[0.62], 130);
  assert.equal(Object.keys(map).length, 2);
});

test("computeScoreYMap: gap is respected exactly", () => {
  const map = computeScoreYMap([0.9, 0.5], { topY: 100, gap: 75 });
  assert.equal(map[0.9], 100);
  assert.equal(map[0.5], 175);
});
