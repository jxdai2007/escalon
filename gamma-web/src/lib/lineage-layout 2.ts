// Compute lineage layout from {layer, parent_id} pairs.
// Pure function — produces stable {x, y} per node id.

import type { LineageNode } from "@/lib/types";

export interface PositionedNode extends LineageNode {
  x: number;
  y: number;
}

const LAYER_X = [80, 230, 380, 530, 680, 830, 980];
const Y_TOP = 60;
const Y_BOT = 480;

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
    const x = LAYER_X[Math.min(layer, LAYER_X.length - 1)];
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
