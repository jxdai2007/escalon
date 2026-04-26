// Design-iteration sandbox for the /runs/:id (loop viewer) screen.
// Renders the loop_running phase with a live ticking event stream.
// No backend required — all data is mocked.
// Route: /runs/sim/loop

import { useState, useEffect, useRef } from "react";
import AppHeader from "@/components/AppHeader";
import { LiveCanvas } from "@/components/viewer/LiveCanvas";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { fmtTokens, fmtUsd, fmtMs, fmtScore } from "@/components/viewer/MetricsBanner.format";
import {
  MOCK_EVENT_HISTORY,
  MOCK_EVENT_FUTURE,
  MOCK_METRICS,
  MOCK_LINEAGE_NODES,
  type MockNode,
} from "@/lib/sim-data";
import type { LoopEvent } from "@/lib/types";

const SIM_LOOP_ID = "sim-loop-coder";
const SIM_BAKEOFF_ID = "sim-bakeoff-coder";

// Ticks a future event into the stream every N ms
const EVENT_INTERVAL_MS = 4_000;

export default function RunViewerSim() {
  const [events, setEvents] = useState<LoopEvent[]>(() =>
    MOCK_EVENT_HISTORY.map((e) => ({ ...e })),
  );
  const futureRef = useRef(MOCK_EVENT_FUTURE.slice());
  const [selectedNode, setSelectedNode] = useState<string | null>("v3");

  useEffect(() => {
    const id = setInterval(() => {
      const next = futureRef.current.shift();
      if (!next) {
        // Loop back through future events with new sequence IDs
        futureRef.current = MOCK_EVENT_FUTURE.map((e, i) => ({
          ...e,
          sequence_id: e.sequence_id + 100 * Math.floor(Date.now() / 10_000),
        }));
        return;
      }
      const stamped: LoopEvent = { ...next, ts: new Date().toISOString() };
      setEvents((es) => [...es, stamped]);
    }, EVENT_INTERVAL_MS);
    return () => clearInterval(id);
  }, []);

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", SIM_BAKEOFF_ID]} />
      <div className="run-shell">
        <SimTopBar />
        <div className="run-body">
          <div className="loop-running-canvas">
            <SimMetricsBanner tick={events.length} />
            <LiveCanvas phase="loop_running" events={events} />
            <SimLineageTree
              nodes={MOCK_LINEAGE_NODES}
              selectedId={selectedNode}
              onSelect={setSelectedNode}
              eventCount={events.length}
            />
          </div>
          <aside className="run-rail">
            <RubricRailMock />
            <ResearchNotesRail events={events} />
          </aside>
        </div>
      </div>
    </main>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function SimTopBar() {
  return (
    <header className="run-top-bar">
      <span className="status-pill">loop_running</span>
      <span className="run-id">{SIM_BAKEOFF_ID}</span>
      <span className="muted">loop: {SIM_LOOP_ID}</span>
      <span style={{ marginLeft: "auto", fontSize: 11, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}>
        ◉ sim mode
      </span>
    </header>
  );
}

function SimMetricsBanner({ tick }: { tick: number }) {
  const m = MOCK_METRICS;
  const totalTokens = m.tokens_in_total + m.tokens_out_total + tick * 1_200;
  const cost = +(m.cost_usd + tick * 0.005).toFixed(3);
  const ciLow = +(m.score_ci_low + tick * 0.0005).toFixed(3);
  const ciHigh = +(m.score_ci_high + tick * 0.0005).toFixed(3);
  const scoreRange = `${fmtScore(ciLow)}–${fmtScore(ciHigh)}`;

  return (
    <div className="metrics-banner">
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">tokens</span>
        <span className="metrics-banner-value">{fmtTokens(totalTokens)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">cost</span>
        <span className="metrics-banner-value">{fmtUsd(cost)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">p50</span>
        <span className="metrics-banner-value">{fmtMs(m.latency_ms_p50)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">p95</span>
        <span className="metrics-banner-value">{fmtMs(m.latency_ms_p95)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">score 95% CI</span>
        <span className="metrics-banner-value">{scoreRange}</span>
      </div>
    </div>
  );
}

interface SimLineageTreeProps {
  nodes: MockNode[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  eventCount: number;
}

function SimLineageTree({ nodes, selectedId, onSelect, eventCount }: SimLineageTreeProps) {
  // Layout: each layer at x = layer * 160 + 80, single node per layer at y = 140
  const W = 800;
  const H = 280;
  const NODE_R = 22;
  const LAYER_W = 160;
  const Y_CENTER = 140;

  const positioned = nodes.map((n) => ({
    ...n,
    cx: n.layer * LAYER_W + 80,
    cy: Y_CENTER,
  }));

  const maxLayer = Math.max(...nodes.map((n) => n.layer));

  return (
    <div className="lineage-tree-wrap" style={{ background: "var(--color-surface-1)", borderRadius: "var(--radius-md)", padding: "1rem 0.5rem" }}>
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-muted)", marginBottom: "0.5rem", paddingLeft: "0.5rem" }}>
        lineage · {nodes.length} nodes · layer {maxLayer}
      </div>
      <svg width={W} height={H} style={{ display: "block", overflow: "visible" }}>
        {/* Edges */}
        {positioned.map((n) => {
          const parent = positioned.find((p) => p.id === n.parentId);
          if (!parent) return null;
          return (
            <line
              key={`edge-${n.id}`}
              x1={parent.cx + NODE_R}
              y1={parent.cy}
              x2={n.cx - NODE_R}
              y2={n.cy}
              stroke="var(--color-border)"
              strokeWidth={1.5}
            />
          );
        })}

        {/* Nodes */}
        {positioned.map((n) => {
          const isSelected = selectedId === n.id;
          const isActive = n.active;
          const color = n.id === "root"
            ? "var(--color-text-muted)"
            : n.accepted
            ? "var(--color-mint)"
            : "var(--color-status-rejected)";

          return (
            <g key={n.id} style={{ cursor: "pointer" }} onClick={() => onSelect(n.id)}>
              {isSelected && (
                <circle cx={n.cx} cy={n.cy} r={NODE_R + 8} fill="none" stroke="var(--color-mint)" strokeOpacity="0.3" strokeWidth="1" />
              )}
              {isActive && (
                <>
                  <circle cx={n.cx} cy={n.cy} r={NODE_R + 2} fill="none" stroke="var(--color-status-running)" strokeOpacity="0.5" strokeWidth="1.5">
                    <animate attributeName="r" from={NODE_R} to={NODE_R + 14} dur="1.6s" repeatCount="indefinite" />
                    <animate attributeName="opacity" from="0.5" to="0" dur="1.6s" repeatCount="indefinite" />
                  </circle>
                  <circle cx={n.cx} cy={n.cy} r={NODE_R + 2} fill="none" stroke="var(--color-accent)" strokeOpacity="0.35" strokeWidth="1">
                    <animate attributeName="r" from={NODE_R} to={NODE_R + 10} dur="1.6s" begin="0.8s" repeatCount="indefinite" />
                    <animate attributeName="opacity" from="0.35" to="0" dur="1.6s" begin="0.8s" repeatCount="indefinite" />
                  </circle>
                </>
              )}
              <circle
                cx={n.cx}
                cy={n.cy}
                r={NODE_R}
                fill="var(--color-surface-2)"
                stroke={isSelected ? "var(--color-mint)" : color}
                strokeWidth={isSelected ? 2 : 1.5}
              />
              <text
                x={n.cx}
                y={n.cy - 2}
                textAnchor="middle"
                fill={color}
                fontSize={10}
                fontFamily="var(--font-mono)"
                fontWeight="600"
              >
                {n.score.toFixed(2)}
              </text>
              {n.id !== "root" && (
                <text
                  x={n.cx}
                  y={n.cy + 10}
                  textAnchor="middle"
                  fill="var(--color-text-faint)"
                  fontSize={8}
                  fontFamily="var(--font-mono)"
                >
                  {n.delta > 0 ? "+" : ""}{n.delta.toFixed(2)}
                </text>
              )}
              {/* Label below node */}
              <text
                x={n.cx}
                y={n.cy + NODE_R + 14}
                textAnchor="middle"
                fill="var(--color-text-secondary)"
                fontSize={9}
                fontFamily="var(--font-mono)"
              >
                {n.label}
              </text>
            </g>
          );
        })}
      </svg>

      {/* Detail panel for selected node */}
      {selectedId && (() => {
        const node = nodes.find((n) => n.id === selectedId);
        if (!node) return null;
        return (
          <div style={{
            marginTop: "0.75rem",
            padding: "0.75rem 1rem",
            background: "var(--color-surface-2)",
            borderRadius: "var(--radius-sm)",
            fontFamily: "var(--font-mono)",
            fontSize: 11,
          }}>
            <div style={{ color: "var(--color-text-primary)", marginBottom: 4 }}>{node.label}</div>
            <div style={{ color: "var(--color-text-muted)" }}>
              score: {node.score.toFixed(3)} · Δ: {node.delta > 0 ? "+" : ""}{node.delta.toFixed(3)} · layer {node.layer}
            </div>
            {node.active && (
              <div style={{ color: "var(--color-status-running)", marginTop: 4 }}>evaluating…</div>
            )}
          </div>
        );
      })()}
    </div>
  );
}

function RubricRailMock() {
  const criteria = [
    { name: "correctness", weight: 3.0, score: 0.74 },
    { name: "style", weight: 1.0, score: 0.68 },
    { name: "efficiency", weight: 0.5, score: 0.71 },
  ];

  return (
    <div className="rail-section">
      <div className="rail-section-title">rubric · humaneval</div>
      {criteria.map((c) => (
        <div key={c.name} style={{ marginBottom: "0.75rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontFamily: "var(--font-mono)", fontSize: 11, marginBottom: 3 }}>
            <span style={{ color: "var(--color-text-secondary)" }}>{c.name}</span>
            <span style={{ color: "var(--color-text-primary)" }}>
              {c.score.toFixed(2)} <span style={{ color: "var(--color-text-muted)" }}>w={c.weight}</span>
            </span>
          </div>
          <div style={{ height: 4, background: "var(--color-border)", borderRadius: 2 }}>
            <div style={{
              width: `${c.score * 100}%`,
              height: "100%",
              background: c.score > 0.7 ? "var(--color-mint)" : "var(--color-accent)",
              borderRadius: 2,
              transition: "width 0.4s ease-out",
            }} />
          </div>
        </div>
      ))}
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)", marginTop: "0.5rem" }}>
        1 version · no drift yet
      </div>
    </div>
  );
}
