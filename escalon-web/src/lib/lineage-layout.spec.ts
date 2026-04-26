import { strict as assert } from "node:assert";
import { test } from "node:test";
import { computeScoreYMap, layoutLineage, computeViewportScroll } from "./lineage-layout.ts";
import type { LineageInput, LineageNodePosition } from "./lineage-layout.ts";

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

test("layoutLineage: empty input returns empty array", () => {
  const positioned = layoutLineage([], { topY: 80, gap: 50, columnX: 200, columnGap: 200 });
  assert.deepEqual(positioned, []);
});

test("layoutLineage: spine progression places each at its score-y", () => {
  const input: LineageInput[] = [
    { id: "P0", layer: 0, score: 0.55, kind: "root" },
    { id: "U1", layer: 1, score: 0.62, kind: "spine" },
    { id: "U2", layer: 2, score: 0.67, kind: "spine" },
  ];
  const positioned = layoutLineage(input, { topY: 80, gap: 50, columnX: 180, columnGap: 200 });
  assert.equal(positioned.length, 3);
  // U2 (best 0.67) at top
  assert.equal(positioned.find((n) => n.id === "U2")!.y, 80);
  // U1 (0.62) one rank down
  assert.equal(positioned.find((n) => n.id === "U1")!.y, 130);
  // P0 (0.55) two ranks down
  assert.equal(positioned.find((n) => n.id === "P0")!.y, 180);
});

test("layoutLineage: x position is columnX + layer * columnGap", () => {
  const input: LineageInput[] = [
    { id: "P0", layer: 0, score: 0.55, kind: "root" },
    { id: "U1", layer: 1, score: 0.62, kind: "spine" },
    { id: "V8", layer: 1, score: 0.58, kind: "veto" },
  ];
  const positioned = layoutLineage(input, { topY: 80, gap: 50, columnX: 180, columnGap: 200 });
  assert.equal(positioned.find((n) => n.id === "P0")!.x, 180);
  assert.equal(positioned.find((n) => n.id === "U1")!.x, 380);
  assert.equal(positioned.find((n) => n.id === "V8")!.x, 380);
});

test("layoutLineage: plateau ties share y", () => {
  const input: LineageInput[] = [
    { id: "U4", layer: 4, score: 0.73, kind: "spine" },
    { id: "U5", layer: 5, score: 0.73, kind: "spine", plateau: true },
  ];
  const positioned = layoutLineage(input, { topY: 80, gap: 50, columnX: 180, columnGap: 200 });
  const u4 = positioned.find((n) => n.id === "U4")!;
  const u5 = positioned.find((n) => n.id === "U5")!;
  assert.equal(u4.y, u5.y);
});

test("layoutLineage: running variant placed above topmost score by 40px", () => {
  const input: LineageInput[] = [
    { id: "U3", layer: 3, score: 0.71, kind: "spine" },
    { id: "Q1", layer: 4, score: null, kind: "run" },
  ];
  const positioned = layoutLineage(input, { topY: 80, gap: 50, columnX: 180, columnGap: 200 });
  const u3 = positioned.find((n) => n.id === "U3")!;
  const q1 = positioned.find((n) => n.id === "Q1")!;
  assert.equal(u3.y, 80);
  assert.equal(q1.y, 40);
});

test("layoutLineage: run-only input places running nodes at topY (no upward offset)", () => {
  const input: LineageInput[] = [
    { id: "Q1", layer: 0, score: null, kind: "run" },
  ];
  const positioned = layoutLineage(input, { topY: 80, gap: 50, columnX: 180, columnGap: 200 });
  const q1 = positioned.find((n) => n.id === "Q1")!;
  // No scored nodes exist → running anchors at topY itself, not above it
  assert.equal(q1.y, 80);
});

test("computeViewportScroll: spine top below desired offset → scrollTop is the difference", () => {
  const r = computeViewportScroll({ spineTopY: 100, desiredViewportY: 60 });
  assert.equal(r.scrollTop, 40);
});

test("computeViewportScroll: spine top equals desired offset → scrollTop = 0", () => {
  const r = computeViewportScroll({ spineTopY: 60, desiredViewportY: 60 });
  assert.equal(r.scrollTop, 0);
});

test("computeViewportScroll: spine top above desired offset clamps to 0 (no negative scroll)", () => {
  const r = computeViewportScroll({ spineTopY: 20, desiredViewportY: 60 });
  assert.equal(r.scrollTop, 0);
});
