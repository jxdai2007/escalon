export interface PanState {
  x: number;
  y: number;
}

export interface PanBounds {
  stageWidth: number;
  stageHeight: number;
  viewportWidth: number;
  viewportHeight: number;
}

export function clampPan(pan: PanState, bounds: PanBounds): PanState {
  const minX = Math.min(0, bounds.viewportWidth - bounds.stageWidth);
  const minY = Math.min(0, bounds.viewportHeight - bounds.stageHeight);
  return {
    x: Math.max(minX, Math.min(0, pan.x)),
    y: Math.max(minY, Math.min(0, pan.y)),
  };
}

export interface AutoScrollInput {
  bounds: PanBounds;
  latestLayerX: number;
  spineTopY: number;
  viewportOffsetX: number;
  viewportOffsetY: number;
}

export function computeAutoScrollTarget(input: AutoScrollInput): PanState {
  const desired: PanState = {
    x: input.viewportOffsetX - input.latestLayerX,
    y: input.viewportOffsetY - input.spineTopY,
  };
  return clampPan(desired, input.bounds);
}

export const DRAG_THRESHOLD_PX = 4;
export const AUTO_SCROLL_LOCKOUT_MS = 2000;
