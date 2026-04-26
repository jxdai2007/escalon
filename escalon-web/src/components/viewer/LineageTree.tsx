import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api } from "@/lib/api";
import { layoutTree, maxLayer } from "@/lib/lineage-layout";
import { strategyDisplay } from "@/lib/types";
import type { PositionedNode } from "@/lib/lineage-layout";
import { fmtTokens, fmtUsd } from "./MetricsBanner.format";

/** Compute delta tokens vs baseline for a given node. */
export function computeDeltas(
  currentTokens: number | null | undefined,
  baselineTokens: number | null | undefined,
): string {
  if (currentTokens == null || baselineTokens == null || baselineTokens === 0) return "";
  const delta = currentTokens - baselineTokens;
  const sign = delta >= 0 ? "+" : "";
  return `${sign}${fmtTokens(Math.abs(delta))}`;
}

interface NodeCircleProps {
  node: PositionedNode;
  current: string | null;
  inAncestry: boolean;
  isWinner: boolean;
  isPrevWinner: boolean;
  vbW: number;
  onClick: (id: string) => void;
  onHover: (id: string | null) => void;
}
function NodeCircle({ node, current, inAncestry, isWinner, isPrevWinner, vbW, onClick, onHover }: NodeCircleProps) {
  const isCurrent = node.id === current;
  const isRunning = !node.accepted && node.score === 0;
  const isRejected = !node.accepted && node.failure_reason != null;
  const r = isCurrent ? 28 : 14;
  const fill = isRunning ? "rgba(240, 184, 108, 0.15)"
    : isRejected ? "rgba(255, 107, 138, 0.10)"
    : isCurrent ? "rgba(110, 136, 232, 0.22)"
    : inAncestry ? "rgba(94, 207, 177, 0.14)"
    : "rgba(110, 136, 232, 0.08)";
  const stroke = isRunning ? "var(--color-status-running)"
    : isRejected ? "var(--color-status-rejected)"
    : isCurrent ? "var(--color-mint)"
    : inAncestry ? "var(--color-mint)"
    : "var(--color-accent-soft)";

  // Floating detail chip on selected node — flips to left when near right edge.
  const chipText = `${strategyDisplay(node.strategy)} → ${node.target}`;
  const chipScore = node.score > 0 ? node.score.toFixed(3) : "…";
  const chipDelta = node.delta_from_parent !== 0
    ? `${node.delta_from_parent >= 0 ? "+" : ""}${node.delta_from_parent.toFixed(3)}`
    : "";
  const chipW = Math.max(140, chipText.length * 6.6);
  const flipLeft = node.x + r + 10 + chipW > vbW - 8;
  const chipX = flipLeft ? Math.max(8, node.x - r - 10 - chipW) : node.x + r + 10;
  const chipY = node.y - r - 36;

  return (
    <g
      className={isCurrent ? "lineage-node--selected" : undefined}
      style={{cursor: "pointer"}}
      onClick={() => onClick(node.id)}
      onMouseEnter={() => onHover(node.id)}
      onMouseLeave={() => onHover(null)}
    >
      {isCurrent && <circle cx={node.x} cy={node.y} r={r + 8} fill="none" stroke="var(--color-mint)" strokeOpacity="0.3" strokeWidth="1"/>}

      {/* Running: two concentric pulses, mint+amber phased */}
      {isRunning && (
        <>
          <circle cx={node.x} cy={node.y} r={r + 2} fill="none" stroke="var(--color-status-running)" strokeOpacity="0.5" strokeWidth="1.5">
            <animate attributeName="r" from={r} to={r + 12} dur="1.6s" repeatCount="indefinite"/>
            <animate attributeName="stroke-opacity" from="0.55" to="0" dur="1.6s" repeatCount="indefinite"/>
          </circle>
          <circle cx={node.x} cy={node.y} r={r + 2} fill="none" stroke="var(--color-mint)" strokeOpacity="0.4" strokeWidth="1">
            <animate attributeName="r" from={r} to={r + 18} dur="1.6s" begin="0.8s" repeatCount="indefinite"/>
            <animate attributeName="stroke-opacity" from="0.4" to="0" dur="1.6s" begin="0.8s" repeatCount="indefinite"/>
          </circle>
        </>
      )}

      {/* Previous winner: brief rose flash on overtake */}
      {isPrevWinner && (
        <circle cx={node.x} cy={node.y} r={r + 4} fill="none" stroke="var(--color-status-rejected)" strokeWidth="2" className="lineage-prev-winner-flash" />
      )}

      <circle className="node-circle" cx={node.x} cy={node.y} r={r} fill={fill} stroke={stroke} strokeWidth={isCurrent ? "4" : "1.4"}/>

      {/* Winner crown — mint chevron above winner node */}
      {isWinner && !isRunning && (
        <g className="lineage-winner-crown">
          <path
            d={`M ${node.x - 7} ${node.y - r - 6} L ${node.x} ${node.y - r - 14} L ${node.x + 7} ${node.y - r - 6}`}
            fill="none" stroke="var(--color-mint)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
          />
          <circle cx={node.x} cy={node.y - r - 14} r="1.5" fill="var(--color-mint)" />
        </g>
      )}

      <text x={node.x} y={node.y + 3} textAnchor="middle" className="node-label title" style={{pointerEvents: "none", fontSize: isCurrent ? "16px" : undefined}}>
        {node.score > 0 ? node.score.toFixed(2) : "…"}
      </text>
      <text x={node.x} y={node.y + r + 14} textAnchor="middle" className="node-score" style={{pointerEvents: "none"}}>
        L{node.layer}
      </text>
      <text x={node.x} y={node.y + r + 26} textAnchor="middle" className="node-score" style={{fill: "var(--color-text-faint)", pointerEvents: "none"}}>
        {strategyDisplay(node.strategy)}
      </text>

      {/* Floating detail chip on selected node */}
      {isCurrent && (
        <g className="lineage-chip" style={{pointerEvents: "none"}}>
          <rect
            x={chipX} y={chipY}
            width={chipW} height="70"
            rx="3" ry="3"
            fill="var(--color-surface-2)"
            stroke="var(--color-border-strong)"
            strokeWidth="1"
          />
          <text x={chipX + 8} y={chipY + 14} className="lineage-chip__label">
            {chipText}
          </text>
          <text x={chipX + 8} y={chipY + 32} className="lineage-chip__score">
            score <tspan className="lineage-chip__num">{chipScore}</tspan>
            {chipDelta && (
              <>
                <tspan dx="10">δ </tspan>
                <tspan className={node.delta_from_parent >= 0 ? "lineage-chip__delta-up" : "lineage-chip__delta-down"}>
                  {chipDelta}
                </tspan>
              </>
            )}
          </text>
          {/* Metric strip */}
          <text x={chipX + 8} y={chipY + 50} className="lineage-chip__metric" style={{fontSize: "9px", fill: "var(--color-text-faint)"}}>
            {node.tokens_in_total != null && `tok ${fmtTokens(node.tokens_in_total + (node.tokens_out_total ?? 0))}`}
            {node.cost_usd != null && node.cost_usd > 0 && ` · ${fmtUsd(node.cost_usd)}`}
          </text>
        </g>
      )}
    </g>
  );
}

interface Props {
  loopId: string;
  currentNodeId: string | null;
  onNodeClick: (id: string) => void;
  onNodeHover?: (id: string | null) => void;
}

export function LineageTree({ loopId, currentNodeId, onNodeClick, onNodeHover }: Props) {
  const tree = useQuery({
    queryKey: ["loop", loopId, "tree"],
    queryFn: () => api.getTree(loopId),
    refetchInterval: 5_000,
  });

  const positioned = useMemo(() => {
    if (!tree.data) return [];
    return layoutTree(tree.data.nodes);
  }, [tree.data]);

  if (tree.isLoading) return <p className="muted">loading tree…</p>;
  if (tree.error) return <p className="error">tree fetch failed</p>;

  const maxL = maxLayer(positioned);
  const VB_W = 1080;
  const VB_H = (maxL + 1) * 120;

  return (
    <svg viewBox={`0 0 ${VB_W} ${VB_H}`} className="lineage-svg">
      {positioned.map((n) => (
        <NodeCircle
          key={n.id}
          node={n}
          current={currentNodeId}
          inAncestry={false}
          isWinner={false}
          isPrevWinner={false}
          vbW={VB_W}
          onClick={onNodeClick}
          onHover={onNodeHover ?? (() => {})}
        />
      ))}
    </svg>
  );
}
