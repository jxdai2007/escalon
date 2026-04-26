// Design-iteration sandbox for the /runs/:id (loop viewer) screen.
// Renders loop_running phase with a live ticking event stream.
// Route: /runs/sim/loop  — no backend required.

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
const EVENT_INTERVAL_MS = 4_000;

export default function RunViewerSim() {
  const [events, setEvents] = useState<LoopEvent[]>(() =>
    MOCK_EVENT_HISTORY.map((e) => ({ ...e })),
  );
  const futureRef = useRef([...MOCK_EVENT_FUTURE]);
  const [selectedNode, setSelectedNode] = useState<string | null>("v3");

  useEffect(() => {
    const id = setInterval(() => {
      const next = futureRef.current.shift();
      if (!next) {
        futureRef.current = MOCK_EVENT_FUTURE.map((e) => ({
          ...e,
          sequence_id: e.sequence_id + 100,
        }));
        return;
      }
      setEvents((es) => [...es, { ...next, ts: new Date().toISOString() }]);
    }, EVENT_INTERVAL_MS);
    return () => clearInterval(id);
  }, []);

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", SIM_BAKEOFF_ID]} />
      <div className="run-shell">
        <header className="run-top-bar">
          <span className="status-pill">loop_running</span>
          <span className="run-id">{SIM_BAKEOFF_ID}</span>
          <span className="muted">loop: {SIM_LOOP_ID}</span>
          <span style={{
            marginLeft: "auto",
            fontSize: 11,
            color: "var(--color-text-faint)",
            fontFamily: "var(--font-mono)",
            letterSpacing: "0.08em",
          }}>
            ◉ sim
          </span>
        </header>

        <div className="run-body">
          {/* Main canvas */}
          <div className="loop-running-canvas">
            <SimMetricsBanner tick={events.length} />
            <LiveCanvas phase="loop_running" events={events} />
            <SimLineageTree
              nodes={MOCK_LINEAGE_NODES}
              selectedId={selectedNode}
              onSelect={setSelectedNode}
            />
          </div>

          {/* Right rail */}
          <aside className="run-rail">
            <SimRubricRail />
            <ResearchNotesRail events={events} />
          </aside>
        </div>
      </div>
    </main>
  );
}

// ── Inline MetricsBanner mock ─────────────────────────────────────────────────

function SimMetricsBanner({ tick }: { tick: number }) {
  const m = MOCK_METRICS;
  const totalTokens = m.tokens_in_total + m.tokens_out_total + tick * 1_200;
  const cost = +(m.cost_usd + tick * 0.005).toFixed(3);
  const ciLow = Math.min(0.98, m.score_ci_low + tick * 0.0005);
  const ciHigh = Math.min(0.99, m.score_ci_high + tick * 0.0005);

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
        <span className="metrics-banner-value">
          {fmtScore(ciLow)}–{fmtScore(ciHigh)}
        </span>
      </div>
    </div>
  );
}

// ── Inline lineage tree mock ──────────────────────────────────────────────────

interface SimLineageTreeProps {
  nodes: MockNode[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

function SimLineageTree({ nodes, selectedId, onSelect }: SimLineageTreeProps) {
  const NODE_R = 22;
  const LAYER_W = 160;
  const Y_BASE = 90;

  const positioned = nodes.map((n) => ({
    ...n,
    cx: n.layer * LAYER_W + NODE_R + 16,
    cy: Y_BASE,
  }));

  const svgW = (nodes.length - 1) * LAYER_W + NODE_R * 2 + 32;
  const svgH = 200;

  const selectedNode = nodes.find((n) => n.id === selectedId);

  return (
    <div style={{ marginTop: 24 }}>
      <div style={{
        fontFamily: "var(--font-mono)",
        fontSize: 10,
        color: "var(--color-text-faint)",
        letterSpacing: "0.12em",
        marginBottom: 12,
        textTransform: "none",
      }}>
        lineage · {nodes.length} nodes · layer {Math.max(...nodes.map((n) => n.layer))}
      </div>

      <div style={{ overflowX: "auto" }}>
        <svg
          width={svgW}
          height={svgH}
          style={{ display: "block", overflow: "visible", minWidth: svgW }}
        >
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
            const nodeColor = n.id === "root"
              ? "var(--color-text-muted)"
              : n.accepted
              ? "var(--color-mint)"
              : "var(--color-status-rejected)";

            return (
              <g
                key={n.id}
                style={{ cursor: "pointer" }}
                onClick={() => onSelect(n.id)}
              >
                {/* Selection ring */}
                {isSelected && (
                  <circle
                    cx={n.cx}
                    cy={n.cy}
                    r={NODE_R + 8}
                    fill="none"
                    stroke="var(--color-mint)"
                    strokeOpacity="0.3"
                    strokeWidth={1}
                  />
                )}

                {/* Active pulse rings */}
                {isActive && (
                  <>
                    <circle cx={n.cx} cy={n.cy} r={NODE_R + 2} fill="none" stroke="var(--color-status-running)" strokeOpacity="0.5" strokeWidth="1.5">
                      <animate attributeName="r" from={NODE_R} to={NODE_R + 14} dur="1.6s" repeatCount="indefinite" />
                      <animate attributeName="opacity" from="0.5" to="0" dur="1.6s" repeatCount="indefinite" />
                    </circle>
                    <circle cx={n.cx} cy={n.cy} r={NODE_R + 2} fill="none" stroke="var(--color-accent)" strokeOpacity="0.35" strokeWidth={1}>
                      <animate attributeName="r" from={NODE_R} to={NODE_R + 10} dur="1.6s" begin="0.8s" repeatCount="indefinite" />
                      <animate attributeName="opacity" from="0.35" to="0" dur="1.6s" begin="0.8s" repeatCount="indefinite" />
                    </circle>
                  </>
                )}

                {/* Node circle */}
                <circle
                  cx={n.cx}
                  cy={n.cy}
                  r={NODE_R}
                  fill="var(--color-surface-2)"
                  stroke={isSelected ? "var(--color-mint)" : nodeColor}
                  strokeWidth={isSelected ? 2 : 1.5}
                />

                {/* Score */}
                <text
                  x={n.cx}
                  y={n.cy - 2}
                  textAnchor="middle"
                  fill={nodeColor}
                  fontSize={10}
                  fontFamily="var(--font-mono)"
                  fontWeight="600"
                >
                  {n.score.toFixed(2)}
                </text>

                {/* Delta */}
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

                {/* Label beneath */}
                <text
                  x={n.cx}
                  y={n.cy + NODE_R + 15}
                  textAnchor="middle"
                  fill="var(--color-text-secondary)"
                  fontSize={9}
                  fontFamily="var(--font-mono)"
                >
                  {n.label.length > 22 ? n.label.slice(0, 20) + "…" : n.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Selected node detail */}
      {selectedNode && (
        <div style={{
          marginTop: 12,
          padding: "10px 14px",
          background: "var(--color-surface-2)",
          border: "1px solid var(--color-border)",
          borderRadius: "var(--radius-sm, 3px)",
          fontFamily: "var(--font-mono)",
          fontSize: 11,
        }}>
          <div style={{ color: "var(--color-text-primary)", marginBottom: 4 }}>
            {selectedNode.label}
          </div>
          <div style={{ color: "var(--color-text-muted)" }}>
            score {selectedNode.score.toFixed(3)} · Δ {selectedNode.delta > 0 ? "+" : ""}
            {selectedNode.delta.toFixed(3)} · layer {selectedNode.layer}
          </div>
          {selectedNode.active && (
            <div style={{ color: "var(--color-status-running)", marginTop: 4 }}>
              evaluating…
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Inline rubric rail mock ───────────────────────────────────────────────────

function SimRubricRail() {
  const criteria = [
    { name: "correctness", weight: 3.0, score: 0.74 },
    { name: "style", weight: 1.0, score: 0.68 },
    { name: "efficiency", weight: 0.5, score: 0.71 },
  ];

  return (
    <div className="rail-section">
      <div className="title">rubric · humaneval</div>
      {criteria.map((c) => (
        <div key={c.name} style={{ marginBottom: 12 }}>
          <div style={{
            display: "flex",
            justifyContent: "space-between",
            fontFamily: "var(--font-mono)",
            fontSize: 11,
            marginBottom: 4,
          }}>
            <span style={{ color: "var(--color-text-secondary)" }}>{c.name}</span>
            <span style={{ color: "var(--color-text-primary)" }}>
              {c.score.toFixed(2)}{" "}
              <span style={{ color: "var(--color-text-muted)" }}>w={c.weight}</span>
            </span>
          </div>
          <div style={{ height: 4, background: "var(--color-border)", borderRadius: 2 }}>
            <div style={{
              width: `${c.score * 100}%`,
              height: "100%",
              background: c.score > 0.7
                ? "var(--color-mint)"
                : "var(--color-accent)",
              borderRadius: 2,
              transition: "width 0.4s ease-out",
            }} />
          </div>
        </div>
      ))}
      <div style={{
        fontFamily: "var(--font-mono)",
        fontSize: 10,
        color: "var(--color-text-muted)",
        marginTop: 4,
      }}>
        1 version · no drift
      </div>
    </div>
  );
}
