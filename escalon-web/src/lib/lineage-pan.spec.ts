import { strict as assert } from "node:assert";
import { test } from "node:test";

import { clampPan, computeAutoScrollTarget, type PanBounds, type PanState } from "./lineage-pan.ts";

const stage = (w: number, h: number) => ({ stageWidth: w, stageHeight: h });

test("clampPan: stage larger than viewport, x clamps to [-(stage-vw), 0]", () => {
  const bounds: PanBounds = { ...stage(1000, 500), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: 0, y: 0 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: -700, y: -400 }, bounds), { x: -600, y: -300 });
  assert.deepEqual(clampPan({ x: 500, y: 500 }, bounds), { x: 0, y: 0 });
});

test("clampPan: stage smaller than viewport, both axes clamp to 0 (no pan needed)", () => {
  const bounds: PanBounds = { ...stage(200, 100), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -50, y: -30 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: 100, y: 100 }, bounds), { x: 0, y: 0 });
});

test("clampPan: stage equals viewport, only x=0,y=0 is valid", () => {
  const bounds: PanBounds = { ...stage(400, 200), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -10, y: -10 }, bounds), { x: 0, y: 0 });
  assert.deepEqual(clampPan({ x: 10, y: 10 }, bounds), { x: 0, y: 0 });
});

test("clampPan: only horizontal axis overflows", () => {
  const bounds: PanBounds = { ...stage(800, 100), viewportWidth: 400, viewportHeight: 200 };
  assert.deepEqual(clampPan({ x: -200, y: -50 }, bounds), { x: -200, y: 0 });
  assert.deepEqual(clampPan({ x: -500, y: 50 }, bounds), { x: -400, y: 0 });
});

test("computeAutoScrollTarget: pans so spineTopY sits at viewportOffsetY", () => {
  const bounds: PanBounds = { ...stage(2000, 600), viewportWidth: 400, viewportHeight: 300 };
  const target = computeAutoScrollTarget({
    bounds,
    latestLayerX: 800,
    spineTopY: 200,
    viewportOffsetX: 100,
    viewportOffsetY: 60,
  });
  assert.deepEqual(target, { x: -700, y: -140 });
});

test("computeAutoScrollTarget: clamps to bounds", () => {
  const bounds: PanBounds = { ...stage(500, 400), viewportWidth: 400, viewportHeight: 300 };
  const target = computeAutoScrollTarget({
    bounds,
    latestLayerX: 200,
    spineTopY: 50,
    viewportOffsetX: 100,
    viewportOffsetY: 60,
  });
  assert.deepEqual(target, { x: -100, y: 0 });
});

test("PanState type roundtrip", () => {
  const s: PanState = { x: -10, y: -20 };
  assert.equal(s.x, -10);
  assert.equal(s.y, -20);
});
