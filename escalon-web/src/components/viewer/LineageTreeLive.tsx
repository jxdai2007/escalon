import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  layoutLineage,
  type LineageInput,
  type LineageNodePosition,
} from "@/lib/lineage-layout";
import {
  clampPan,
  computeAutoScrollTarget,
  DRAG_THRESHOLD_PX,
  AUTO_SCROLL_LOCKOUT_MS,
  type PanBounds,
  type PanState,
} from "@/lib/lineage-pan";
import { LineageDetailPanel } from "./LineageDetailPanel";
import { MetaStateBar } from "./MetaStateBar";
import type { SimMetaPeriods } from "@/lib/sim-data";

interface Props {
  nodes: LineageInput[];
  meta: SimMetaPeriods;
  labels: Record<string, { strategy?: string; target?: string; rationale?: string }>;
  initialSelected?: string | null;
  /** Loop id — when provided, the detail panel will fetch full NodeDetail
   * (diff, judge council, per-criterion) for the selected node. */
  loopId?: string | null;
  /** Controlled selection — when provided, the parent owns selectedId and
   * onSelect drives a sibling-rendered detail panel. */
  selectedId?: string | null;
  onSelect?: (id: string | null) => void;
  /** When true, suppress the inline detail panel — useful when the parent
   * renders the detail panel as a sibling (e.g. in the right rail). */
  suppressInlineDetail?: boolean;
}

const COL_X = 180;
const COL_GAP = 200;
const TOP_Y = 80;
const SCORE_GAP = 50;
const RUN_OFFSET = 40;
const VIEWPORT_OFFSET_X = 120;
const VIEWPORT_OFFSET_Y = 60;

// Map verbose strategy ids to terse 1-2 word display labels. Static map
// covers known strategies; unknowns fall back to the first segment of the
// id, truncated. Composed strategies always collapse to "composed".
const STRATEGY_SHORT: Record<string, string> = {
  "prompt-rewrite": "rewrite",
  "critic-insert": "critic",
  "self-consistency": "consistency",
  "self-refine": "refine",
  "few-shot": "few-shot",
  "chain-of-thought": "cot",
  "tool-use": "tools",
  "tool-router": "router",
  "decompose": "decompose",
  "reflect": "reflect",
  "verify": "verify",
};
export function shortStrategyName(s?: string | null): string | null {
  if (!s) return null;
  if (s.startsWith("composed:")) return "composed";
  const core = s.includes(":") ? s.split(":").pop()! : s;
  const head = core.split("+")[0];
  return STRATEGY_SHORT[head] ?? head.slice(0, 14);
}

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

export function LineageTreeLive({
  nodes,
  meta,
  labels,
  initialSelected,
  loopId,
  selectedId: controlledSelectedId,
  onSelect,
  suppressInlineDetail,
}: Props) {
  // Two-pass layout: first pass with default gap to discover layerCount,
  // then second pass with an adaptive gap that stretches the stage to fill
  // the viewport (with 20% overflow so omnidirectional pan stays meaningful).
  const draftLayerCount = useMemo(
    () => Math.max(0, ...nodes.map((n) => n.layer)) + 1,
    [nodes],
  );

  const viewportRef = useRef<HTMLDivElement>(null);
  const [viewportSize, setViewportSize] = useState({ w: 0, h: 0 });

  const adaptiveColGap = useMemo(() => {
    if (viewportSize.w === 0 || draftLayerCount <= 1) return COL_GAP;
    const usable = viewportSize.w * 1.2 - COL_X;
    const computed = usable / (draftLayerCount + 0.5);
    return Math.max(COL_GAP, computed);
  }, [viewportSize.w, draftLayerCount]);

  const positioned = useMemo(
    () =>
      layoutLineage(nodes, {
        topY: TOP_Y,
        gap: SCORE_GAP,
        columnX: COL_X,
        columnGap: adaptiveColGap,
        runOffsetY: RUN_OFFSET,
      }),
    [nodes, adaptiveColGap],
  );

  const layerCount = useMemo(
    () => Math.max(0, ...positioned.map((n) => n.layer)) + 1,
    [positioned],
  );

  const stageWidth = Math.max(viewportSize.w, COL_X + layerCount * adaptiveColGap + adaptiveColGap / 2);
  const stageHeight = useMemo(
    () => Math.max(700, ...positioned.map((n) => n.y + 60)),
    [positioned],
  );

  const spineTopY = useMemo(() => {
    const ys = positioned
      .filter((n) => n.kind === "spine" || n.kind === "run")
      .map((n) => n.y);
    return ys.length > 0 ? Math.min(...ys) : TOP_Y;
  }, [positioned]);

  const latestLayerX = COL_X + Math.max(0, layerCount - 1) * adaptiveColGap;

  const isControlled = controlledSelectedId !== undefined;
  const [uncontrolledSelectedId, setUncontrolledSelectedId] = useState<string | null>(initialSelected ?? null);
  const selectedId = isControlled ? controlledSelectedId ?? null : uncontrolledSelectedId;
  const setSelectedId = (next: string | null) => {
    if (isControlled) {
      onSelect?.(next);
    } else {
      setUncontrolledSelectedId(next);
      onSelect?.(next);
    }
  };
  const selected = positioned.find((n) => n.id === selectedId) ?? null;

  const [pan, setPan] = useState<PanState>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  // True only for the brief window of programmatic auto-scroll. User input
  // (wheel + drag) snaps instantly; the eased transform is reserved for
  // the auto-recenter on layer advance.
  const [animateNext, setAnimateNext] = useState(false);
  const dragStart = useRef<{ pointerX: number; pointerY: number; panX: number; panY: number } | null>(null);
  const dragMoved = useRef(false);
  const lastUserInputAt = useRef<number>(0);

  const bounds = useMemo<PanBounds>(
    () => ({
      stageWidth,
      stageHeight,
      viewportWidth: viewportSize.w,
      viewportHeight: viewportSize.h,
    }),
    [stageWidth, stageHeight, viewportSize.w, viewportSize.h],
  );
  // Mirror bounds into a ref so the wheel listener mounts once and reads
  // the latest layout without re-binding on every pan tick.
  const boundsRef = useRef(bounds);
  useEffect(() => { boundsRef.current = bounds; }, [bounds]);

  useLayoutEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setViewportSize({ w: el.clientWidth, h: el.clientHeight });
    });
    ro.observe(el);
    setViewportSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (viewportSize.w === 0 || viewportSize.h === 0) return;
    const elapsed = performance.now() - lastUserInputAt.current;
    if (elapsed < AUTO_SCROLL_LOCKOUT_MS && lastUserInputAt.current !== 0) return;
    const target = computeAutoScrollTarget({
      bounds,
      latestLayerX,
      spineTopY,
      viewportOffsetX: VIEWPORT_OFFSET_X,
      viewportOffsetY: VIEWPORT_OFFSET_Y,
    });
    setAnimateNext(true);
    setPan(target);
    const id = window.setTimeout(() => setAnimateNext(false), 420);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [latestLayerX, spineTopY, viewportSize.w, viewportSize.h]);

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    setAnimateNext(false);
    dragStart.current = {
      pointerX: e.clientX,
      pointerY: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };
    dragMoved.current = false;
  }

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    const ds = dragStart.current;
    if (!ds) return;
    const dx = e.clientX - ds.pointerX;
    const dy = e.clientY - ds.pointerY;
    if (!dragMoved.current && Math.hypot(dx, dy) < DRAG_THRESHOLD_PX) return;
    dragMoved.current = true;
    if (!isDragging) setIsDragging(true);
    setPan(clampPan({ x: ds.panX + dx, y: ds.panY + dy }, boundsRef.current));
    lastUserInputAt.current = performance.now();
  }

  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    try {
      (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {
      // ignore — pointer may already be released
    }
    dragStart.current = null;
    requestAnimationFrame(() => setIsDragging(false));
  }

  // React's onWheel is passive by default, so we attach manually with passive:false
  // to allow preventDefault and own the gesture (no page scroll while panning the tree).
  // Wheel deltas are coalesced via rAF — high-frequency trackpads (120Hz) emit many
  // events per frame; without coalescing each fires a separate React render and the
  // CSS transition layers them into a crunchy, laggy feel.
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    let rafId: number | null = null;
    let pendingDx = 0;
    let pendingDy = 0;
    const flush = () => {
      const dx = pendingDx;
      const dy = pendingDy;
      pendingDx = 0;
      pendingDy = 0;
      rafId = null;
      setPan((prev) => clampPan({ x: prev.x - dx, y: prev.y - dy }, boundsRef.current));
    };
    const handler = (e: WheelEvent) => {
      e.preventDefault();
      pendingDx += e.deltaX;
      pendingDy += e.deltaY;
      lastUserInputAt.current = performance.now();
      if (rafId == null) {
        setAnimateNext(false);
        rafId = requestAnimationFrame(flush);
      }
    };
    el.addEventListener("wheel", handler, { passive: false });
    return () => {
      el.removeEventListener("wheel", handler);
      if (rafId != null) cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <div className="lvr-tree-wrap">
      <div
        className="lvr-pan-viewport"
        ref={viewportRef}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        style={{ cursor: isDragging ? "grabbing" : "grab" }}
      >
        <div
          className="lvr-pan-stage"
          style={{
            width: stageWidth,
            height: stageHeight,
            transform: `translate3d(${pan.x}px, ${pan.y}px, 0)`,
            transition: animateNext && !isDragging
              ? "transform 380ms cubic-bezier(0.22, 1, 0.36, 1)"
              : "none",
          }}
        >
          <MetaStateBar
            layerCount={layerCount}
            columnX={COL_X}
            columnGap={COL_GAP}
            meta={meta}
          />
          <svg
            className="lvr-chart"
            width={stageWidth}
            height={stageHeight}
            viewBox={`0 0 ${stageWidth} ${stageHeight}`}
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
                  y2={stageHeight - 40}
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
                  label={labels[n.id]}
                  selected={n.id === selectedId}
                  onClick={() => {
                    if (dragMoved.current) return;
                    setSelectedId(n.id === selectedId ? null : n.id);
                  }}
                />
              ))}
            </g>
          </svg>
          <LayerLabels positioned={positioned} layerCount={layerCount} meta={meta} stageWidth={stageWidth} />
        </div>
      </div>

      {selected && !suppressInlineDetail && (
        <LineageDetailPanel
          node={selected}
          labels={labels}
          loopId={loopId ?? null}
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
  label,
  selected,
  onClick,
}: {
  node: LineageNodePosition;
  label?: { strategy?: string; target?: string; rationale?: string };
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
  // Label only successes (root = baseline, spine = accepted). Vetoed nodes
  // get only their score chip — keeps the canvas readable.
  const refText =
    node.kind === "root"
      ? "baseline"
      : node.kind === "spine"
      ? shortStrategyName(label?.strategy)
      : null;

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
      {refText && (
        <text
          className={`lvr-ref ${node.kind}${node.plateau ? " plateau" : ""}${selected ? " selected" : ""}`}
          x={node.x}
          y={node.y - hh - 10}
          textAnchor="middle"
        >
          {refText}
        </text>
      )}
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
    </g>
  );
}

function LayerLabels({
  positioned,
  layerCount,
  meta,
  stageWidth,
}: {
  positioned: LineageNodePosition[];
  layerCount: number;
  meta: SimMetaPeriods;
  stageWidth: number;
}) {
  return (
    <svg
      className="lvr-labels"
      width={stageWidth}
      height={30}
      viewBox={`0 0 ${stageWidth} 30`}
      style={{ position: "absolute", left: 0, bottom: 0, pointerEvents: "none" }}
    >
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
