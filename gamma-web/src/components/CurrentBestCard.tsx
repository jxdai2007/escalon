import type { LineageNode } from "../lib/types";

interface CurrentBestCardProps {
  node: LineageNode | null;
  baselineScore: number;
  onOpenDetail: (nodeId: string) => void;
}

export function CurrentBestCard({
  node,
  baselineScore,
  onOpenDetail,
}: CurrentBestCardProps) {
  if (!node) {
    return (
      <p className="font-mono text-xs text-text-muted">no accepted versions yet</p>
    );
  }
  const delta = node.score - baselineScore;
  const positive = delta >= 0;
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between">
        <span className="font-mono text-sm">{node.id}</span>
        <span className="text-[11px] uppercase tracking-wider text-text-muted">
          layer {node.layer}
        </span>
      </div>
      <div className="font-mono text-lg leading-none">
        {node.score.toFixed(3)}{" "}
        <span
          className={
            positive
              ? "text-[color:var(--color-status-accepted)] text-sm"
              : "text-[color:var(--color-status-rejected)] text-sm"
          }
        >
          ({positive ? "+" : ""}
          {delta.toFixed(3)})
        </span>
      </div>
      <p className="text-xs text-text-secondary font-mono truncate">
        via {node.strategy || "baseline"}
      </p>
      <button
        onClick={() => onOpenDetail(node.id)}
        className="text-xs text-accent hover:underline mt-1"
      >
        view full diff →
      </button>
    </div>
  );
}
