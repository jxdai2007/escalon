// Pure positioning helper for HelpHint popover.
// Extracted so it can be unit-tested under node:test without a DOM.

export interface AnchorRect {
  top: number;
  bottom: number;
  left: number;
  width: number;
}

export interface PopoverCoords {
  top: number;
  left: number;
  placement: "top" | "bottom";
}

export interface PopoverGeometry {
  popoverWidth: number;
  popoverHeight: number;
  margin: number;
  viewportWidth: number;
  viewportHeight: number;
}

/**
 * Compute the fixed-position coords for a HelpHint popover anchored to a
 * trigger button. Prefers placement above the anchor; flips below when the
 * popover would clip the top edge. Always clamps `left` so the popover stays
 * within the viewport horizontal bounds.
 */
export function computeHelpHintPosition(
  anchor: AnchorRect,
  geom: PopoverGeometry,
): PopoverCoords {
  const { popoverWidth, popoverHeight, margin, viewportWidth } = geom;

  let placement: "top" | "bottom" = "top";
  let top = anchor.top - popoverHeight - margin;
  if (top < margin) {
    placement = "bottom";
    top = anchor.bottom + margin;
  }

  let left = anchor.left + anchor.width / 2 - popoverWidth / 2;
  const maxLeft = Math.max(margin, viewportWidth - popoverWidth - margin);
  left = Math.max(margin, Math.min(maxLeft, left));

  return { top, left, placement };
}
