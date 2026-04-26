// Pure layout primitives for the lineage tree viewer.
// Compute lineage layout from {layer, parent_id} pairs.
// Pure function — produces stable {x, y} per node id.

export interface ScoreYMapOpts {
  /** Y position assigned to the highest score in the input. */
  topY: number;
  /** Vertical gap (px) between adjacent unique scores. */
  gap: number;
}

/**
 * Map each unique score to a y-position, highest score at topY,
 * descending by `gap` per rank. Ties (e.g. plateau where iter N+1
 * scores identically to iter N) collapse to one y row — this is
 * the plateau invariant.
 */
export function computeScoreYMap(
  scores: number[],
  opts: ScoreYMapOpts,
): Record<number, number> {
  const unique = Array.from(new Set(scores)).sort((a, b) => b - a);
  const map: Record<number, number> = {};
  unique.forEach((s, i) => {
    map[s] = opts.topY + i * opts.gap;
  });
  return map;
}

import type { LineageNode } from "@/lib/types";

export interface PositionedNode extends LineageNode {
  x: number;
  y: number;
}

export const LAYER_X_FIRST = 80;
export const LAYER_X_STEP = 150;
export const LAYER_X_TAIL_PAD = 80;
const Y_TOP = 60;
const Y_BOT = 480;
export const LAYER_Y_TOP = Y_TOP;
export const LAYER_Y_BOT = Y_BOT;
export const LAYER_Y_TAIL_PAD = 60;

export function layerX(layer: number): number {
  return LAYER_X_FIRST + layer * LAYER_X_STEP;
}

export function layoutTree(nodes: LineageNode[]): PositionedNode[] {
  if (nodes.length === 0) return [];
  // Group by layer
  const byLayer = new Map<number, LineageNode[]>();
  for (const n of nodes) {
    if (!byLayer.has(n.layer)) byLayer.set(n.layer, []);
    byLayer.get(n.layer)!.push(n);
  }
  // Sort within layer by parent's y (or insertion order if no parent yet)
  const positions = new Map<string, { x: number; y: number }>();
  const layers = [...byLayer.keys()].sort((a, b) => a - b);
  for (const layer of layers) {
    const list = byLayer.get(layer)!;
    // Stable sort: by parent's y if parent positioned, else by id
    list.sort((a, b) => {
      const pa = a.parent_id ? positions.get(a.parent_id)?.y ?? 0 : 0;
      const pb = b.parent_id ? positions.get(b.parent_id)?.y ?? 0 : 0;
      if (pa !== pb) return pa - pb;
      return a.id.localeCompare(b.id);
    });
    const x = layerX(layer);
    const span = Y_BOT - Y_TOP;
    if (list.length === 1) {
      positions.set(list[0].id, { x, y: (Y_TOP + Y_BOT) / 2 });
    } else {
      const step = span / (list.length - 1);
      list.forEach((n, i) => {
        positions.set(n.id, { x, y: Y_TOP + i * step });
      });
    }
  }
  return nodes.map((n) => ({
    ...n,
    x: positions.get(n.id)!.x,
    y: positions.get(n.id)!.y,
  }));
}

export function maxLayer(nodes: LineageNode[]): number {
  return nodes.reduce((m, n) => Math.max(m, n.layer), 0);
}

export type NodeKind = "root" | "spine" | "run" | "veto";

export interface LineageInput {
  id: string;
  layer: number;
  /** Final score; null for unscored running variants. */
  score: number | null;
  kind: NodeKind;
  /** True when this spine node tied or under-performed its parent. */
  plateau?: boolean;
}

export interface LineageNodePosition extends LineageInput {
  x: number;
  y: number;
}

export interface LayoutOpts extends ScoreYMapOpts {
  /** X coordinate of layer 0. */
  columnX: number;
  /** X delta between adjacent layer columns. */
  columnGap: number;
  /** Pixels above topmost scored node to place the unscored running variant. */
  runOffsetY?: number;
}

/**
 * Position each input node at (columnX + layer * columnGap, score-y).
 * Unscored running variants are placed `runOffsetY` (default 40) above
 * the topmost scored node — they'll snap to their real y once scored.
 */
export function layoutLineage(
  inputs: LineageInput[],
  opts: LayoutOpts,
): LineageNodePosition[] {
  const runOffset = opts.runOffsetY ?? 40;
  const scored = inputs
    .map((n) => n.score)
    .filter((s): s is number => s != null);
  const yMap = computeScoreYMap(scored, opts);
  const topY = scored.length > 0 ? Math.min(...Object.values(yMap)) : opts.topY;
  const runY = scored.length > 0 ? topY - runOffset : opts.topY;

  return inputs.map((n) => ({
    ...n,
    x: opts.columnX + n.layer * opts.columnGap,
    y: n.score == null ? runY : yMap[n.score],
  }));
}

export interface ViewportScrollInput {
  spineTopY: number;
  desiredViewportY: number;
}

export interface ViewportScrollOutput {
  scrollTop: number;
}

/**
 * Compute scrollTop so the spine top lands at desiredViewportY in the visible
 * area. Clamped to 0 — when the spine is already above the desired offset,
 * we just sit at the top of the chart.
 */
export function computeViewportScroll(
  input: ViewportScrollInput,
): ViewportScrollOutput {
  return {
    scrollTop: Math.max(0, input.spineTopY - input.desiredViewportY),
  };
}
