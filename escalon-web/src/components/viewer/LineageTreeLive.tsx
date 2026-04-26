import { useEffect, useMemo, useRef, useState } from "react";
import {
  layoutLineage,
  computeViewportScroll,
  type LineageInput,
  type LineageNodePosition,
} from "@/lib/lineage-layout";
import { LineageDetailPanel } from "./LineageDetailPanel";
import { MetaStateBar } from "./MetaStateBar";
import type { SimMetaPeriods } from "@/lib/sim-data";

interface Props {
  nodes: LineageInput[];
  meta: SimMetaPeriods;
  labels: Record<string, { strategy?: string; target?: string; rationale?: string }>;
  initialSelected?: string | null;
}

const COL_X = 180;
const COL_GAP = 200;
const TOP_Y = 80;
const SCORE_GAP = 50;
const RUN_OFFSET = 40;
const VIEWPORT_OFFSET = 60;
const VSCROLL_HEIGHT = 360;

function nodeHalfWidth(kind: LineageNodePosition["kind"]): number {
  switch (kind) {
    case "veto": return 16;
    case "root": return 22;
    default:     return 26;
  }
}
function nodeHalfHeight(kind: LineageNodePosition["kind"]): number {
  switch (kind) {
    case "veto": return 7;
    case "root": return 10;
    default:     return 14;
  }
}

export function LineageTreeLive({ nodes, meta, labels, initialSelected }: Props) {
  const positioned = useMemo(
    () =>
      layoutLineage(nodes, {
        topY: TOP_Y,
        gap: SCORE_GAP,
        columnX: COL_X,
        columnGap: COL_GAP,
        runOffsetY: RUN_OFFSET,
      }),
    [nodes],
  );

  const layerCount = useMemo(
    () => Math.max(0, ...positioned.map((n) => n.layer)) + 1,
    [positioned],
  );

  const totalWidth = COL_X + layerCount * COL_GAP + COL_GAP / 2;
  const chartHeight = useMemo(
    () => Math.max(700, ...positioned.map((n) => n.y + 60)),
    [positioned],
  );

  const spineTopY = useMemo(() => {
    const ys = positioned
      .filter((n) => n.kind === "spine" || n.kind === "run")
      .map((n) => n.y);
    return ys.length > 0 ? Math.min(...ys) : TOP_Y;
  }, [positioned]);

  const [selectedId, setSelectedId] = useState<string | null>(initialSelected ?? null);
  const selected = positioned.find((n) => n.id === selectedId) ?? null;

  const hscrollRef = useRef<HTMLDivElement>(null);
  const vscrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const h = hscrollRef.current;
    if (!h) return;
    h.scrollTo({ left: h.scrollWidth, behavior: "smooth" });
  }, [layerCount]);

  useEffect(() => {
    const v = vscrollRef.current;
    if (!v) return;
    const { scrollTop } = computeViewportScroll({
      spineTopY,
      desiredViewportY: VIEWPORT_OFFSET,
    });
    v.scrollTo({ top: scrollTop, behavior: "smooth" });
  }, [spineTopY]);

  return (
    <div className="lvr-tree-wrap">
      <div className="lvr-hscroll" ref={hscrollRef}>
        <div className="lvr-content" style={{ width: totalWidth }}>
          <MetaStateBar
            layerCount={layerCount}
            columnX={COL_X}
            columnGap={COL_GAP}
            meta={meta}
          />
          <div
            className="lvr-vscroll"
            ref={vscrollRef}
            style={{ height: VSCROLL_HEIGHT }}
          >
            <svg
              className="lvr-chart"
              width={totalWidth}
              height={chartHeight}
              viewBox={`0 0 ${totalWidth} ${chartHeight}`}
            >
              {Array.from({ length: layerCount }).map((_, i) => {
                const x = COL_X + i * COL_GAP;
                return (
                  <line
                    key={`axis-${i}`}
                    className="lvr-axis-line"
                    x1={x}
                    y1={20}
                    x2={x}
                    y2={chartHeight - 40}
                  />
                );
              })}

              <SpineBus positioned={positioned} />
              <VetoTraces positioned={positioned} />

              <g className="lvr-stage">
                {positioned.map((n) => (
                  <NodeBox
                    key={n.id}
                    node={n}
                    selected={n.id === selectedId}
                    onClick={() => setSelectedId(n.id === selectedId ? null : n.id)}
                  />
                ))}
              </g>
            </svg>
          </div>
          <LayerLabels positioned={positioned} layerCount={layerCount} meta={meta} />
        </div>
      </div>

      {selected && (
        <LineageDetailPanel
          node={selected}
          labels={labels}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}

function SpineBus({ positioned }: { positioned: LineageNodePosition[] }) {
  const spine = positioned
    .filter((n) => n.kind === "root" || n.kind === "spine")
    .sort((a, b) => a.layer - b.layer);
  const run = positioned.find((n) => n.kind === "run");

  const segments: Array<{ d: string; plateau: boolean }> = [];
  for (let i = 1; i < spine.length; i++) {
    const a = spine[i - 1];
    const b = spine[i];
    const ax = a.x + nodeHalfWidth(a.kind);
    const bx = b.x - nodeHalfWidth(b.kind);
    const midX = (a.x + b.x) / 2;
    const isPlateau = !!b.plateau || a.y === b.y;
    const d = isPlateau
      ? `M ${ax} ${a.y} L ${bx} ${b.y}`
      : `M ${ax} ${a.y} L ${midX} ${a.y} L ${midX} ${b.y} L ${bx} ${b.y}`;
    segments.push({ d, plateau: isPlateau });
  }

  return (
    <g>
      {segments.map((s, i) => (
        <path
          key={`bus-${i}`}
          className={`lvr-bus-spine ${s.plateau ? "plateau" : ""}`}
          d={s.d}
        />
      ))}
      {run && spine.length > 0 && (() => {
        const prev = spine[spine.length - 1];
        const ax = prev.x + nodeHalfWidth(prev.kind);
        const bx = run.x - nodeHalfWidth(run.kind);
        const midX = (prev.x + run.x) / 2;
        const d = prev.y === run.y
          ? `M ${ax} ${prev.y} L ${bx} ${run.y}`
          : `M ${ax} ${prev.y} L ${midX} ${prev.y} L ${midX} ${run.y} L ${bx} ${run.y}`;
        return <path className="lvr-bus-run" d={d} />;
      })()}
    </g>
  );
}

function VetoTraces({ positioned }: { positioned: LineageNodePosition[] }) {
  const vetoes = positioned.filter((n) => n.kind === "veto");
  return (
    <g>
      {vetoes.map((v) => {
        const parent = positioned
          .filter((p) => (p.kind === "spine" || p.kind === "root") && p.layer === v.layer - 1)
          .sort((a, b) => b.layer - a.layer)[0];
        if (!parent) return null;
        const ax = parent.x + nodeHalfWidth(parent.kind);
        const bx = v.x - nodeHalfWidth(v.kind);
        const midX = (parent.x + v.x) / 2;
        const d = parent.y === v.y
          ? `M ${ax} ${parent.y} L ${bx} ${v.y}`
          : `M ${ax} ${parent.y} L ${midX} ${parent.y} L ${midX} ${v.y} L ${bx} ${v.y}`;
        return <path key={`veto-${v.id}`} className="lvr-trace-veto" d={d} />;
      })}
    </g>
  );
}

function NodeBox({
  node,
  selected,
  onClick,
}: {
  node: LineageNodePosition;
  selected: boolean;
  onClick: () => void;
}) {
  const hw = nodeHalfWidth(node.kind);
  const hh = nodeHalfHeight(node.kind);
  const x = node.x - hw;
  const y = node.y - hh;
  const w = hw * 2;
  const h = hh * 2;

  const cls = [
    "lvr-box",
    node.kind,
    node.plateau ? "plateau" : "",
    selected ? "selected" : "",
  ].filter(Boolean).join(" ");

  const score = node.score == null ? "···" : node.score.toFixed(2);

  return (
    <g className={`lvr-node l${node.layer}`} style={{ cursor: "pointer" }} onClick={onClick}>
      <rect className={cls} x={x} y={y} width={w} height={h} rx={2} ry={2} />
      <text
        className={`lvr-val ${node.kind}${node.plateau ? " plateau" : ""}`}
        x={node.x}
        y={node.y + (node.kind === "veto" ? 3 : 5)}
        textAnchor="middle"
      >
        {score}
      </text>
      {node.kind !== "veto" && (
        <>
          <text
            className={`lvr-ref ${node.kind}${node.plateau ? " plateau" : ""}`}
            x={node.x}
            y={node.y - hh - 10}
            textAnchor="middle"
          >
            {node.id}
            {selected ? " ★" : ""}
          </text>
          {node.kind === "spine" && node.score != null && (
            <text
              className={`lvr-tag spine${node.plateau ? " plateau" : ""}`}
              x={node.x}
              y={node.y + hh + 18}
              textAnchor="middle"
            >
              {node.plateau ? "±0.00 · plateau" : "pass"}
            </text>
          )}
        </>
      )}
    </g>
  );
}

function LayerLabels({
  positioned,
  layerCount,
  meta,
}: {
  positioned: LineageNodePosition[];
  layerCount: number;
  meta: SimMetaPeriods;
}) {
  const totalWidth = COL_X + layerCount * COL_GAP + COL_GAP / 2;
  return (
    <svg className="lvr-labels" width={totalWidth} height={30} viewBox={`0 0 ${totalWidth} 30`}>
      {Array.from({ length: layerCount }).map((_, i) => {
        const x = COL_X + i * COL_GAP;
        const isFlag = meta.flags.find((f) => f.layer === i);
        const isLive = positioned.some((n) => n.layer === i && n.kind === "run");
        const cls = isFlag ? "plateau" : isLive ? "live" : "";
        const text = i === 0
          ? "L0 · BASE"
          : isFlag
          ? `L${i} · ${isFlag.kind.toUpperCase()}`
          : isLive
          ? `L${i} · IN FLIGHT`
          : `L${i} · ${positioned.filter((n) => n.layer === i).length} ATTEMPTS`;
        return (
          <text
            key={`lbl-${i}`}
            className={`lvr-axis-label ${cls}`}
            x={x}
            y={20}
            textAnchor="middle"
          >
            {text}
          </text>
        );
      })}
    </svg>
  );
}
