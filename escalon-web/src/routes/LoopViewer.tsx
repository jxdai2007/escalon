import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber, CubeC, HelpHint, Pill, StatusDot } from "@/components/primitives";
import { api } from "@/lib/api";
import { useLoopEvents } from "@/lib/sse";
import { useLoopBlocks } from "@/lib/loop-blocks";
import {
  layerX,
  layoutTree,
  maxLayer,
  LAYER_X_FIRST,
  LAYER_X_TAIL_PAD,
  LAYER_Y_BOT,
  LAYER_Y_TAIL_PAD,
  type PositionedNode,
} from "@/lib/lineage-layout";
import {
  GLOSSARY,
  STRATEGY_CATALOG,
} from "@/lib/escalon-data";
import {
  strategyBackend,
  strategyDisplay,
  type DirectiveSubmit,
  type LineageNode,
  type LoopEvent,
} from "@/lib/types";
import { ResearchNotesRail } from "../components/viewer/ResearchNotesRail";
import { RubricRail } from "../components/viewer/RubricRail";
import { PlateauModal } from "../components/viewer/PlateauModal";
import { useRubricVersions } from "@/lib/rubric-versions";
import { useUIStore } from "@/store/useUIStore";
import { NodeDetailPanel } from "../components/NodeDetailPanel";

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
            width={chipW} height="42"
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
        </g>
      )}
    </g>
  );
}

interface LineageTreeProps {
  tree: PositionedNode[];
  current: string | null;
  onSelect: (id: string) => void;
}
function LineageTree({ tree, current, onSelect }: LineageTreeProps) {
  const layers = maxLayer(tree);
  const layerXs = Array.from({ length: layers + 1 }, (_, i) => layerX(i));
  const edges = tree.filter((n) => n.parent_id).map((n) => ({ from: n.parent_id!, to: n.id }));
  const vbW = Math.max(900, (layerXs[layerXs.length - 1] ?? LAYER_X_FIRST) + LAYER_X_TAIL_PAD);
  const vbH = LAYER_Y_BOT + LAYER_Y_TAIL_PAD;
  const [hovered, setHovered] = useState<string | null>(null);
  // Hover ancestry chain (hovered → root) lights up the lineage in mint.
  const ancestry = useMemo(() => {
    const s = new Set<string>();
    if (!hovered) return s;
    let cur: PositionedNode | undefined = tree.find((n) => n.id === hovered);
    while (cur) {
      s.add(cur.id);
      const parentId: string | null = cur.parent_id;
      cur = parentId ? tree.find((n) => n.id === parentId) : undefined;
    }
    return s;
  }, [hovered, tree]);
  // Best-path (root → highest score node) — permanent mint trace.
  const bestPathIds = useMemo(() => {
    const s = new Set<string>();
    const best = tree.reduce<PositionedNode | null>(
      (a, b) => (b.score > 0 && (!a || b.score > a.score) ? b : a),
      null,
    );
    if (!best) return s;
    let cur: PositionedNode | undefined = best;
    while (cur) {
      s.add(cur.id);
      const parentId: string | null = cur.parent_id;
      cur = parentId ? tree.find((n) => n.id === parentId) : undefined;
    }
    return s;
  }, [tree]);
  // Winner = current best-score node. Track prev winner to flash on overtake.
  const winnerId = useMemo(() => {
    const best = tree.reduce<PositionedNode | null>(
      (a, b) => (b.score > 0 && (!a || b.score > a.score) ? b : a),
      null,
    );
    return best?.id ?? null;
  }, [tree]);
  const prevWinnerRef = useRef<string | null>(null);
  const [prevWinnerId, setPrevWinnerId] = useState<string | null>(null);
  useEffect(() => {
    if (winnerId && prevWinnerRef.current && winnerId !== prevWinnerRef.current) {
      const old = prevWinnerRef.current;
      setPrevWinnerId(old);
      const t = setTimeout(() => setPrevWinnerId((p) => (p === old ? null : p)), 1200);
      return () => clearTimeout(t);
    }
    prevWinnerRef.current = winnerId;
  }, [winnerId]);
  useEffect(() => { prevWinnerRef.current = winnerId; }, [winnerId]);
  return (
    <svg width="100%" height="100%" viewBox={`0 0 ${vbW} ${vbH}`} preserveAspectRatio="xMidYMid meet">
      <defs>
        <marker id="arr-c" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0,0 L10,5 L0,10 Z" fill="var(--color-border-strong)"/>
        </marker>
      </defs>
      {layerXs.map((x, i) => (
        <g key={i}>
          <line x1={x} y1={40} x2={x} y2={vbH - 40} stroke="var(--color-border)" strokeDasharray="2 6" strokeOpacity="0.6"/>
          <text x={x} y={30} textAnchor="middle" fontFamily="JetBrains Mono" fontSize="9" fill="var(--color-text-faint)" letterSpacing="0.16em">L{i}</text>
        </g>
      ))}
      {edges.map((e) => {
        const a = tree.find((n) => n.id === e.from);
        const b = tree.find((n) => n.id === e.to);
        if (!a || !b) return null;
        const mx = (a.x + b.x) / 2;
        const path = `M ${a.x + 14} ${a.y} C ${mx} ${a.y}, ${mx} ${b.y}, ${b.x - 16} ${b.y}`;
        const onPath = current && (b.id === current || a.id === current);
        const inAncestry = ancestry.has(a.id) && ancestry.has(b.id);
        const isBestPath = bestPathIds.has(a.id) && bestPathIds.has(b.id);
        const cls = [
          "lineage-edge",
          inAncestry ? "ancestry" : "",
          onPath ? "active" : "",
          isBestPath ? "lineage-edge--best-path" : "",
        ].filter(Boolean).join(" ");
        const stroke = isBestPath
          ? "var(--color-mint)"
          : inAncestry
            ? "var(--color-mint)"
            : onPath ? "var(--color-accent)" : "var(--color-border-strong)";
        return (
          <path
            key={e.to}
            className={cls}
            d={path}
            fill="none"
            stroke={stroke}
            strokeWidth={isBestPath ? "2" : inAncestry || onPath ? "1.4" : "1"}
            strokeOpacity={isBestPath ? "0.9" : inAncestry ? "0.9" : onPath ? "0.8" : "0.5"}
            markerEnd="url(#arr-c)"
          />
        );
      })}
      {tree.map((n) => (
        <NodeCircle
          key={n.id}
          node={n}
          current={current}
          inAncestry={ancestry.has(n.id) && n.id !== hovered}
          isWinner={n.id === winnerId}
          isPrevWinner={n.id === prevWinnerId}
          vbW={vbW}
          onClick={onSelect}
          onHover={setHovered}
        />
      ))}
    </svg>
  );
}

const STRATEGY_OPTIONS = Object.keys(STRATEGY_CATALOG);

function fmtTime(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
}

function eventLabel(e: LoopEvent): { text: string; marker: string; type: string } {
  switch (e.kind) {
    case "variant_accepted":
      return { text: `accepted · +${(e.data.delta as number ?? 0).toFixed(2)}`, marker: "✓", type: "accepted" };
    case "variant_rejected":
      return { text: `rejected · ${e.data.reason ?? "regressed"}`, marker: "✗", type: "rejected" };
    case "variant_scored":
      return { text: `scored · ${(e.data.score as number ?? 0).toFixed(2)}`, marker: "○", type: "running" };
    case "variant_built":
      return { text: `built variant · ${strategyDisplay(String(e.data.strategy ?? "?"))} → ${e.data.target ?? "?"}`, marker: "○", type: "running" };
    case "variant_build_failed":
      return { text: `build failed · ${e.data.reason ?? "?"}`, marker: "✗", type: "rejected" };
    case "strategy_picked":
      return { text: `picked · ${strategyDisplay(String(e.data.strategy ?? "?"))} → ${e.data.target ?? "?"}`, marker: "▸", type: "user" };
    case "diagnosis_done":
      return { text: `diagnose · ${e.data.summary ?? "complete"}`, marker: "↯", type: "running" };
    case "iteration_start":
      return { text: `iter ${e.data.iter ?? "?"} · layer ${e.data.layer ?? "?"}`, marker: "○", type: "running" };
    case "layer_advanced":
      return { text: `layer ${e.data.layer ?? "?"} advanced`, marker: "▸", type: "user" };
    case "user_directive":
      return { text: `directive · ${e.data.kind ?? "?"} · ${e.data.strategy ?? ""}`, marker: "▸", type: "user" };
    case "loop_paused":
      return { text: "loop paused", marker: "❚❚", type: "user" };
    case "baseline_scored":
      return { text: `baseline · ${(e.data.score as number ?? 0).toFixed(2)}`, marker: "●", type: "running" };
    case "regression_detected":
      return { text: `regression detected · ${e.data.reason ?? ""}`, marker: "↯", type: "rejected" };
    default:
      return { text: e.kind, marker: "·", type: "running" };
  }
}

export default function LoopViewerPage() {
  const { id: loopId } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const showToast = useUIStore((s) => s.showToast);
  const pushRecent = useUIStore((s) => s.pushRecentLoop);

  useEffect(() => { if (loopId) pushRecent(loopId); }, [loopId, pushRecent]);

  // Loop summary (fish out from listLoops cache or refetch)
  const { data: listData } = useQuery({
    queryKey: ["loops"],
    queryFn: () => api.listLoops({ limit: 100 }),
    refetchInterval: 5_000,
  });
  const loop = listData?.loops.find((l) => l.id === loopId);

  // Tree
  const treeQ = useQuery({
    queryKey: ["loop", loopId, "tree"],
    queryFn: () => api.getTree(loopId!),
    enabled: !!loopId,
    refetchInterval: 4_000,
  });
  const rawNodes: LineageNode[] = treeQ.data?.nodes ?? [];
  const positioned = useMemo(() => layoutTree(rawNodes), [rawNodes]);

  // Events via SSE
  const [events, setEvents] = useState<LoopEvent[]>([]);
  const { status: sseStatus } = useLoopEvents(loopId, (ev) => {
    setEvents((es) => [ev, ...es].slice(0, 60));
    // Refresh tree when a node changes
    if (ev.kind === "variant_accepted" || ev.kind === "variant_rejected" || ev.kind === "variant_built") {
      qc.invalidateQueries({ queryKey: ["loop", loopId, "tree"] });
    }
  });

  // Selected node
  const [selectedId, setSelectedId] = useState<string | null>(null);
  useEffect(() => {
    if (!selectedId && positioned.length > 0) {
      const running = positioned.find((n) => !n.accepted && n.failure_reason == null);
      setSelectedId(running?.id ?? positioned[positioned.length - 1].id);
    }
  }, [positioned, selectedId]);

  // Full node detail (includes eval_metadata with anchors_used)
  const nodeDetailQ = useQuery({
    queryKey: ["loop", loopId, "node", selectedId],
    queryFn: () => api.getNode(loopId!, selectedId!),
    enabled: !!loopId && !!selectedId,
  });

  // Form state
  const [strategy, setStrategy] = useState("prompt-rewrite");
  const { blocks: loopBlocks } = useLoopBlocks(loopId);
  const { versions: rubricVersions } = useRubricVersions(loopId, events);
  const currentRubricCriteria = rubricVersions.length > 0
    ? rubricVersions[rubricVersions.length - 1].criteria
    : [];
  const [target, setTarget] = useState<string>("");
  // Default the target to the first available block once we have them.
  useEffect(() => {
    if (!target && loopBlocks.length > 0) {
      setTarget(loopBlocks[0].id);
    }
  }, [loopBlocks, target]);
  const [rationale, setRationale] = useState("");
  // Halt confirm state — two-step inline confirm replaces native confirm()
  const [haltArmed, setHaltArmed] = useState(false);
  useEffect(() => {
    if (!haltArmed) return;
    const t = setTimeout(() => setHaltArmed(false), 4000);
    return () => clearTimeout(t);
  }, [haltArmed]);
  // Clear rationale when strategy changes — avoids stale per-strategy notes
  useEffect(() => { setRationale(""); }, [strategy]);

  // Mutations
  const pauseM = useMutation({
    mutationFn: () => api.pause(loopId!),
    onSuccess: () => { showToast("loop paused", "info"); qc.invalidateQueries({ queryKey: ["loops"] }); },
  });
  const resumeM = useMutation({
    mutationFn: () => api.resume(loopId!),
    onSuccess: () => { showToast("loop resumed", "info"); qc.invalidateQueries({ queryKey: ["loops"] }); },
  });
  const haltM = useMutation({
    mutationFn: () => api.halt(loopId!),
    onSuccess: () => { showToast("loop halted", "info"); qc.invalidateQueries({ queryKey: ["loops"] }); },
  });
  const directiveM = useMutation({
    mutationFn: (d: DirectiveSubmit) => api.submitDirective(loopId!, d),
    onSuccess: () => {
      showToast(`queued ${strategy} → ${target}`, "success");
      qc.invalidateQueries({ queryKey: ["loop", loopId, "tree"] });
    },
    onError: (e: Error) => showToast(`directive failed: ${e.message}`, "error"),
  });

  if (!loopId) return <Navigate404 />;
  if (!loop && !listData) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "loops", "…"]}/>
        <div style={{padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
          loading loop…
        </div>
      </main>
    );
  }
  if (!loop) return <Navigate404 />;

  const node = positioned.find((n) => n.id === selectedId);
  const bestNode = positioned.reduce<PositionedNode | null>(
    (a, b) => (b.score > 0 && (!a || b.score > a.score) ? b : a),
    null,
  );

  const handlePause = () => {
    if (loop.status === "running") pauseM.mutate();
    else resumeM.mutate();
  };
  const handleHalt = () => {
    if (!haltArmed) {
      setHaltArmed(true);
      return;
    }
    setHaltArmed(false);
    haltM.mutate();
  };
  const handleQueue = () => {
    directiveM.mutate({
      kind: "try_strategy",
      strategy: strategyBackend(strategy),
      target,
      nl_instruction: rationale || undefined,
    });
  };

  const nextLayer = maxLayer(positioned) + 1;

  return (
    <main className="main">
      <AppHeader
        crumbs={["workspace", "loops", loop.name ?? loop.id]}
        right={
          <>
            <Pill variant="warn"><StatusDot status={loop.status}/>{loop.status} · iter {loop.iters}</Pill>
            <button className="btn-ghost" onClick={handlePause} disabled={pauseM.isPending || resumeM.isPending}>
              {loop.status === "running" ? "pause" : "resume"}
            </button>
            <button
              className={`btn-ghost btn-halt${haltArmed ? " is-armed" : ""}`}
              onClick={handleHalt}
              disabled={haltM.isPending}
              aria-label={haltArmed ? "click again to confirm halt" : "halt loop"}
            >{haltArmed ? "click again to halt" : "halt"}</button>
          </>
        }
      />

      <div className="viewer">
        <div className="viewer-canvas">
          <div className="viewer-canvas-header">
            <div className="viewer-title">
              <CubeC size={22}/>
              <span>[ {loop.name ?? loop.id} ]</span>
              <Pill variant="muted">{loop.agent_archetype} · {loop.layers} layers</Pill>
            </div>
            <div className="viewer-meta">
              <div className="item">
                <span>baseline <HelpHint term="baseline" def={GLOSSARY.baseline}/></span>
                <span className="v"><AnimatedNumber value={loop.baseline_score} format={(n) => n.toFixed(2)}/></span>
              </div>
              <div className="item">
                <span>best <HelpHint term="best" def={GLOSSARY.best}/></span>
                <span className="v" style={{color: "var(--color-mint)"}}>
                  <AnimatedNumber value={loop.best_score} format={(n) => n.toFixed(2)}/>
                </span>
              </div>
              <div className="item">
                <span>Δ <HelpHint term="delta" def={GLOSSARY.delta}/></span>
                <span className="v" style={{color: loop.delta >= 0 ? "var(--color-status-accepted)" : "var(--color-status-rejected)"}}>
                  {loop.delta >= 0 ? "+" : ""}
                  <AnimatedNumber value={loop.delta} format={(n) => n.toFixed(2)}/>
                </span>
              </div>
              <div className="item">
                <span>iters <HelpHint term="iter" def={GLOSSARY.iter}/></span>
                <span className="v"><AnimatedNumber value={loop.iters} format={(n) => Math.round(n).toString()} duration={400}/></span>
              </div>
            </div>
          </div>

          <div className="lineage-stage">
            {positioned.length === 0 && (
              <div style={{padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
                no nodes yet — waiting for baseline
              </div>
            )}
            {positioned.length > 0 && (
              <LineageTree tree={positioned} current={selectedId} onSelect={setSelectedId}/>
            )}
            {node && (
              <div
                className="node-tooltip"
                style={{
                  position: "absolute",
                  left: Math.min(node.x + 30, 700),
                  top: Math.min(node.y - 20, 380),
                }}
              >
                <div className="title">
                  L{node.layer} · {node.score > 0 ? node.score.toFixed(2) : "running…"}{" "}
                  {node.score > 0 && node.parent_id && (
                    <span style={{color: "var(--color-mint)", fontSize: 10}}>
                      {(() => {
                        const p = positioned.find((x) => x.id === node.parent_id);
                        return p && p.score > 0 ? `+${(node.score - p.score).toFixed(2)}` : "";
                      })()}
                    </span>
                  )}
                </div>
                <div className="meta">
                  <div className="row"><span>strategy</span><span className="v">{strategyDisplay(node.strategy)}</span></div>
                  <div className="row"><span>target block</span><span className="v">{node.target}</span></div>
                  <div className="row"><span>parent</span><span className="v">{node.parent_id ?? "root"}</span></div>
                  <div className="row"><span>source</span><span className="v">{node.source}</span></div>
                  {node.failure_reason && (
                    <div className="row"><span>failure</span><span className="v">{node.failure_reason}</span></div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        <aside className="viewer-rail">
          <div className="rail-section">
            <h3 className="title">
              events{" "}
              <span
                className="count"
                style={{
                  color:
                    sseStatus === "open"
                      ? "var(--color-text-muted)"
                      : sseStatus === "reconnecting"
                        ? "var(--color-status-rejected)"
                        : "var(--color-text-faint)",
                }}
                aria-live="polite"
              >
                {sseStatus === "open" && `live · ${events.length}`}
                {sseStatus === "connecting" && "connecting…"}
                {sseStatus === "reconnecting" && "stream lost · retrying"}
              </span>
            </h3>
            <div className="event-list">
              {events.length === 0 && sseStatus === "open" && (
                <div style={{color: "var(--color-text-faint)", fontFamily: "var(--font-mono)", fontSize: 11}}>
                  awaiting events…
                </div>
              )}
              {events.length === 0 && sseStatus === "reconnecting" && (
                <div style={{color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)", fontSize: 11}}>
                  stream disconnected · last cursor preserved · auto-reconnect every 1.5s
                </div>
              )}
              {events.map((e, i) => {
                const lbl = eventLabel(e);
                return (
                  <div key={i} className={`event-row is-${lbl.type}`}>
                    <span className="time">{fmtTime(e.ts)}</span>
                    <span className="marker">{lbl.marker}</span>
                    <span className="body">{lbl.text}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <ResearchNotesRail events={events} />
          {loopId && <RubricRail loopId={loopId} events={events} />}

          {nodeDetailQ.data && loopId && (
            <div className="rail-section">
              <h3 className="title">selected node</h3>
              <NodeDetailPanel node={nodeDetailQ.data} loopId={loopId} />
            </div>
          )}

          <div className="rail-section">
            <h3 className="title">current best <span className="count">{bestNode ? `L${bestNode.layer}` : "—"}</span></h3>
            {bestNode ? (
              <div className="best-card">
                <div className="best-row">
                  <div className="best-score">
                    <span className="baseline">{loop.baseline_score.toFixed(2)}</span>
                    <span className="arrow">→</span>
                    <span>{bestNode.score.toFixed(2)}</span>
                  </div>
                  <Pill variant="mint">+{(bestNode.score - loop.baseline_score).toFixed(2)}</Pill>
                </div>
                <div className="best-meta">
                  <Pill variant="accent">{strategyDisplay(bestNode.strategy)}</Pill>
                  <Pill variant="muted">→ {bestNode.target}</Pill>
                  <Pill variant="muted">layer {bestNode.layer}</Pill>
                </div>
                {bestNode.rationale && (
                  <div style={{fontFamily: "var(--font-mono)", fontSize: 10.5, color: "var(--color-text-muted)", lineHeight: 1.55, paddingTop: 8, borderTop: "1px solid var(--color-border)"}}>
                    {bestNode.rationale}
                  </div>
                )}
              </div>
            ) : (
              <div style={{color: "var(--color-text-faint)", fontFamily: "var(--font-mono)", fontSize: 11}}>
                no nodes yet
              </div>
            )}
          </div>

          <div className="rail-section">
            <h3 className="title">propose strategy</h3>
            <div style={{display: "flex", flexDirection: "column", gap: 12}}>
              <div className="field">
                <div className="field-label">strategy <HelpHint term="strategy" def={GLOSSARY.strategy}/></div>
                <div className="tag-list">
                  {STRATEGY_OPTIONS.map((s) => (
                    <span
                      key={s}
                      className={`tag ${s === strategy ? "selected" : ""}`}
                      onClick={() => setStrategy(s)}
                      title={STRATEGY_CATALOG[s]?.description}
                    >{s}</span>
                  ))}
                </div>
                {STRATEGY_CATALOG[strategy] && (
                  <div
                    style={{
                      marginTop: 8,
                      padding: "8px 10px",
                      border: "1px solid var(--color-border)",
                      borderRadius: 2,
                      fontFamily: "var(--font-mono)",
                      fontSize: 10.5,
                      color: "var(--color-text-secondary)",
                      background: "rgba(255,255,255,0.01)",
                      lineHeight: 1.55,
                    }}
                  >
                    <div style={{display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6}}>
                      <Pill variant="muted">{STRATEGY_CATALOG[strategy].cost}</Pill>
                      <Pill
                        variant={STRATEGY_CATALOG[strategy].safety === "always" ? "mint" : "warn"}
                      >
                        {STRATEGY_CATALOG[strategy].safety === "always"
                          ? "safety: always"
                          : `safety: conditional · veto on ${STRATEGY_CATALOG[strategy].forbidden_when?.join(", ") ?? "—"}`}
                      </Pill>
                      <Pill variant="muted">{STRATEGY_CATALOG[strategy].granularity}</Pill>
                    </div>
                    <div style={{color: "var(--color-text-muted)"}}>
                      {STRATEGY_CATALOG[strategy].when_it_helps}
                    </div>
                  </div>
                )}
              </div>
              <div className="field">
                <div className="field-label">target block <HelpHint term="blocks" def={GLOSSARY.blocks}/></div>
                <div className="tag-list">
                  {loopBlocks.map((b) => (
                    <span
                      key={b.id}
                      className={`tag ${b.id === target ? "selected" : ""}`}
                      onClick={() => setTarget(b.id)}
                    >
                      {b.id}
                    </span>
                  ))}
                </div>
                {STRATEGY_CATALOG[strategy]?.granularity === "inter-block" && (
                  <div style={{marginTop: 6, fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)"}}>
                    inter-block strategy · target marks the downstream consumer
                  </div>
                )}
              </div>
              <div className="field">
                <div className="field-label">rationale (optional) <HelpHint term="rationale" def={GLOSSARY.rationale}/></div>
                <textarea
                  className="textarea"
                  placeholder={`why ${strategy} on this loop?`}
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  style={{minHeight: 56}}
                />
              </div>
              <button
                className="btn-primary"
                style={{padding: "9px 12px"}}
                onClick={handleQueue}
                disabled={directiveM.isPending}
              >
                queue layer {nextLayer} · {strategy} → {target}
              </button>
            </div>
          </div>
        </aside>
      </div>

      {loopId && (
        <PlateauModal
          loopId={loopId}
          events={events}
          currentRubric={currentRubricCriteria}
        />
      )}
    </main>
  );
}

function Navigate404() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "loops", "?"]}/>
      <div style={{padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)", lineHeight: 1.7}}>
        no node in lineage for that id. layer search returned ∅.
        <br/>
        <Link to="/loops" className="link">→ back to loops</Link>
      </div>
    </main>
  );
}
