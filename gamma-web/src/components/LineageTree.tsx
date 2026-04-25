import { useMemo } from "react";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Node,
  type Edge,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { LineageNode } from "../lib/types";

interface LineageTreeProps {
  nodes: LineageNode[];
  selectedNodeId: string | null;
  onNodeClick: (nodeId: string) => void;
}

const NODE_W = 160;
const NODE_H = 64;
const GAP_X = 32;
const GAP_Y = 56;

type LineageNodeData = {
  node: LineageNode;
  selected: boolean;
};

function LineageNodeCard({ data }: NodeProps<Node<LineageNodeData>>) {
  const n = data.node;
  let dotClass = "rejected";
  if (n.source === "root") dotClass = "accepted";
  else if (n.accepted) dotClass = "accepted";
  else if (n.source === "user") dotClass = "user";
  else if (n.source === "auto" && n.failure_reason?.includes("regression"))
    dotClass = "regression";

  const deltaPositive = n.delta_from_parent >= 0;
  const borderClass = data.selected
    ? "border-accent ring-1 ring-accent"
    : n.accepted
      ? "border-[color:var(--color-accent)]/60"
      : "border-border";

  return (
    <div
      className={`relative bg-surface border rounded px-2.5 py-2 font-mono text-[11px] leading-tight transition-colors ${borderClass}`}
      style={{ width: NODE_W, height: NODE_H }}
    >
      <Handle type="target" position={Position.Top} className="!opacity-0" />
      <div className="flex items-center gap-1">
        <span className={`status-dot ${dotClass}`} />
        <span className="truncate">{n.id}</span>
      </div>
      <p className="text-text-muted truncate mt-0.5">
        {n.strategy || (n.source === "root" ? "baseline" : "—")}
      </p>
      <p className="mt-1 flex items-baseline justify-between">
        <span>{n.score.toFixed(2)}</span>
        {n.source !== "root" && (
          <span
            className={
              deltaPositive
                ? "text-[color:var(--color-status-accepted)]"
                : "text-[color:var(--color-status-rejected)]"
            }
          >
            {deltaPositive ? "+" : ""}
            {n.delta_from_parent.toFixed(2)}
          </span>
        )}
      </p>
      <Handle type="source" position={Position.Bottom} className="!opacity-0" />
    </div>
  );
}

const nodeTypes = { lineageNode: LineageNodeCard };

export function LineageTree({
  nodes,
  selectedNodeId,
  onNodeClick,
}: LineageTreeProps) {
  const { rfNodes, rfEdges } = useMemo(() => {
    const byLayer = new Map<number, LineageNode[]>();
    for (const n of nodes) {
      if (!byLayer.has(n.layer)) byLayer.set(n.layer, []);
      byLayer.get(n.layer)!.push(n);
    }
    const rf: Node<LineageNodeData>[] = [];
    for (const [layer, layerNodes] of byLayer) {
      layerNodes.sort((a, b) => a.id.localeCompare(b.id));
      const totalW = layerNodes.length * NODE_W + (layerNodes.length - 1) * GAP_X;
      const startX = -totalW / 2;
      layerNodes.forEach((n, i) => {
        rf.push({
          id: n.id,
          type: "lineageNode",
          position: {
            x: startX + i * (NODE_W + GAP_X),
            y: layer * (NODE_H + GAP_Y),
          },
          data: { node: n, selected: n.id === selectedNodeId },
        });
      });
    }
    const edges: Edge[] = nodes
      .filter((n) => n.parent_id)
      .map((n) => ({
        id: `${n.parent_id}-${n.id}`,
        source: n.parent_id!,
        target: n.id,
        style: {
          stroke: n.accepted
            ? "var(--color-accent)"
            : "var(--color-border)",
          strokeWidth: n.accepted ? 2 : 1,
        },
      }));
    return { rfNodes: rf, rfEdges: edges };
  }, [nodes, selectedNodeId]);

  if (nodes.length === 0) {
    return (
      <div className="w-full h-full flex items-center justify-center text-text-muted font-mono text-sm">
        no versions yet
      </div>
    );
  }

  return (
    <div className="w-full h-full">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={nodeTypes}
        onNodeClick={(_, node) => onNodeClick(node.id)}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        minZoom={0.3}
        maxZoom={1.8}
        nodesDraggable={false}
        nodesConnectable={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="var(--color-border)" gap={24} size={1} />
        <Controls
          showInteractive={false}
          className="!bg-surface !border-border"
        />
      </ReactFlow>
    </div>
  );
}
