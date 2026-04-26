import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  computeHelpHintPosition,
  type AnchorRect,
  type PopoverGeometry,
} from "./primitives.helphint";

const GEOM: PopoverGeometry = {
  popoverWidth: 280,
  popoverHeight: 80,
  margin: 8,
  viewportWidth: 1024,
  viewportHeight: 768,
};

function anchorAt(opts: Partial<AnchorRect> & { top: number; left: number }): AnchorRect {
  return {
    top: opts.top,
    bottom: opts.bottom ?? opts.top + (opts.width ?? 14),
    left: opts.left,
    width: opts.width ?? 14,
  };
}

test("placement is 'top' when there is room above", () => {
  const coords = computeHelpHintPosition(
    anchorAt({ top: 200, left: 500 }),
    GEOM,
  );
  assert.equal(coords.placement, "top");
  // top = 200 - 80 - 8 = 112
  assert.equal(coords.top, 112);
});

test("placement flips to 'bottom' when popover would clip the top edge", () => {
  const coords = computeHelpHintPosition(
    anchorAt({ top: 20, left: 500 }),
    GEOM,
  );
  assert.equal(coords.placement, "bottom");
  // top = bottom + margin = (20 + 14) + 8 = 42
  assert.equal(coords.top, 42);
});

test("left is centered on the anchor when there is room", () => {
  const coords = computeHelpHintPosition(
    anchorAt({ top: 200, left: 500, width: 14 }),
    GEOM,
  );
  // center = 500 + 7 = 507; left = 507 - 140 = 367
  assert.equal(coords.left, 367);
});

test("left clamps to the left margin when anchor is near the left edge", () => {
  const coords = computeHelpHintPosition(
    anchorAt({ top: 200, left: 4, width: 14 }),
    GEOM,
  );
  // raw left = 4 + 7 - 140 = -129 → clamped to margin (8)
  assert.equal(coords.left, 8);
});

test("left clamps to the right margin when anchor is near the right edge", () => {
  const coords = computeHelpHintPosition(
    anchorAt({ top: 200, left: 1010, width: 14 }),
    GEOM,
  );
  // viewportWidth - popoverWidth - margin = 1024 - 280 - 8 = 736
  assert.equal(coords.left, 736);
});

test("when viewport is narrower than popover, left clamps to margin (not negative)", () => {
  const narrow: PopoverGeometry = { ...GEOM, viewportWidth: 200 };
  const coords = computeHelpHintPosition(
    anchorAt({ top: 200, left: 100, width: 14 }),
    narrow,
  );
  assert.equal(coords.left, narrow.margin);
});
