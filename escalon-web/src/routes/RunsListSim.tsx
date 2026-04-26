// Design-iteration sandbox for the /runs (live loops list) screen.
// Route: /runs/sim  — no backend required, all data mocked.

import { useState, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber, HelpHint, Kbd, Sparkline, StatusDot } from "@/components/primitives";
import { ARCHETYPE_GLYPH, GLOSSARY } from "@/lib/escalon-data";
import { fmtTokens, fmtUsd } from "@/components/viewer/MetricsBanner.format";
import { MOCK_LOOP_LIST } from "@/lib/sim-data";
import type { LoopListEntry, LoopStatus } from "@/lib/types";

const LIVE_STATUSES: LoopStatus[] = ["running", "plateau"];
const FILTERS: (LoopStatus | "all")[] = ["all", "running", "plateau"];

function elapsedLabel(startedAt: string): string {
  const ms = Date.now() - new Date(startedAt).getTime();
  const m = Math.floor(ms / 60_000);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export default function RunsListSim() {
  const navigate = useNavigate();
  const [filter, setFilter] = useState<LoopStatus | "all">("all");
  const [search, setSearch] = useState("");
  const [tick, setTick] = useState(0);

  // Animate numbers forward every 3s to simulate live polling
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 3_000);
    return () => clearInterval(id);
  }, []);

  const loops: LoopListEntry[] = MOCK_LOOP_LIST.map((l, i) => ({
    ...l,
    iters: l.iters + tick * (i === 2 ? 0 : 1),
    tokens_total: (l.tokens_total ?? 0) + tick * (i === 0 ? 800 : i === 1 ? 2_400 : 0),
    cost_usd: +(((l.cost_usd ?? 0) + tick * (i === 0 ? 0.003 : i === 1 ? 0.009 : 0)).toFixed(3)),
    best_score: +(Math.min(0.99, l.best_score + tick * (i === 0 ? 0.002 : i === 1 ? 0.001 : 0)).toFixed(3)),
    delta: +(Math.min(0.5, l.delta + tick * (i === 0 ? 0.002 : i === 1 ? 0.001 : 0)).toFixed(3)),
  }));

  const counts = FILTERS.reduce<Record<string, number>>((acc, f) => {
    acc[f] = f === "all" ? loops.length : loops.filter((l) => l.status === f).length;
    return acc;
  }, {});

  const filtered = loops
    .filter((l) => filter === "all" || l.status === filter)
    .filter((l) =>
      !search ||
      (l.name ?? "").toLowerCase().includes(search.toLowerCase()) ||
      l.agent_archetype.toLowerCase().includes(search.toLowerCase()),
    );

  const running = loops.filter((l) => l.status === "running").length;
  const positiveCount = loops.filter((l) => l.delta > 0).length;
  const avgUplift = loops.length
    ? (loops.reduce((s, l) => s + l.delta, 0) / loops.length).toFixed(2)
    : "0";
  const totalIters = loops.reduce((s, l) => s + l.iters, 0);
  const totalCostUsd = loops.reduce((s, l) => s + (l.cost_usd ?? 0), 0);
  const totalTokens = loops.reduce((s, l) => s + (l.tokens_total ?? 0), 0);
  const bestLoop = loops.reduce<LoopListEntry | null>(
    (a, b) => (!a || b.delta > a.delta ? b : a),
    null,
  );

  return (
    <main className="main">
      <AppHeader
        crumbs={["workspace", "runs"]}
        right={
          <Link className="btn-ghost" to="/runs/sim/loop">open loop viewer →</Link>
        }
      />

      {/* KPI strip */}
      <div className="stats" style={{ gridTemplateColumns: "repeat(5, 1fr)" }}>
        <div className="stat">
          <div className="label">
            active runs <HelpHint term="active runs" def="runs currently in running status. polled every 3s." />
          </div>
          <div className="value">
            <AnimatedNumber value={running} format={(n) => Math.round(n).toString()} duration={400} />
            {" "}<span className="unit">/ {loops.length} total</span>
          </div>
          <div className="delta" style={{ color: running > 0 ? "var(--color-status-running)" : "var(--color-text-muted)" }}>
            {running > 0 ? "● running now" : "○ all idle"}
          </div>
        </div>

        <div className="stat">
          <div className="label">avg uplift <HelpHint term="avg uplift" def="mean rubric Δ (best − baseline) across active runs." /></div>
          <div className="value">
            {Number(avgUplift) > 0 ? "+" : ""}
            <AnimatedNumber value={Number(avgUplift)} format={(n) => n.toFixed(2)} />
            {" "}<span className="unit">rubric Δ</span>
          </div>
          <div className="delta" style={{ color: "var(--color-text-muted)" }}>
            across {loops.length} run{loops.length === 1 ? "" : "s"}
          </div>
        </div>

        <div className="stat">
          <div className="label">best run <HelpHint term="best run" def="run with the largest positive Δ." /></div>
          <div className="value" style={{ color: bestLoop && bestLoop.delta > 0 ? "var(--color-mint)" : "var(--color-text-primary)" }}>
            {bestLoop ? (bestLoop.delta >= 0 ? "+" : "") : ""}
            <AnimatedNumber value={bestLoop?.delta ?? 0} format={(n) => n.toFixed(2)} />
            {" "}<span className="unit">rubric Δ</span>
          </div>
          <div className="delta" style={{ color: "var(--color-text-muted)" }}>
            {bestLoop?.name ? `${bestLoop.name} · ` : ""}{positiveCount}/{loops.length} positive
          </div>
        </div>

        <div className="stat">
          <div className="label">total iters <HelpHint term="total iters" def={GLOSSARY.iter} /></div>
          <div className="value">
            <AnimatedNumber value={totalIters} format={(n) => Math.round(n).toLocaleString()} duration={500} />
            {" "}<span className="unit">across runs</span>
          </div>
          <div className="delta" style={{ color: "var(--color-text-muted)" }}>live</div>
        </div>

        <div className="stat">
          <div className="label">total cost <HelpHint term="total cost" def="sum of model cost (USD) across all active runs" /></div>
          <div className="value">
            <AnimatedNumber value={totalCostUsd} format={(n) => fmtUsd(n)} duration={500} />
          </div>
          <div className="delta" style={{ color: "var(--color-text-muted)" }}>
            {fmtTokens(totalTokens)} tok
          </div>
        </div>
      </div>

      {/* Toolbar: filters + search */}
      <div className="toolbar">
        <div className="filters">
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              className={`filter-chip ${filter === f ? "active" : ""}`}
              onClick={() => setFilter(f)}
            >
              {f}{" "}
              <span style={{ color: "var(--color-text-faint)", marginLeft: 4 }}>{counts[f] ?? 0}</span>
            </button>
          ))}
        </div>
        <div className="search">
          <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
            <circle cx="5" cy="5" r="3.5" stroke="currentColor" />
            <path d="M7.5 7.5l2.5 2.5" stroke="currentColor" strokeLinecap="round" />
          </svg>
          <input
            placeholder="search by name, archetype…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Kbd>/</Kbd>
        </div>
      </div>

      {/* Table */}
      <div style={{ flex: 1, overflow: "auto" }}>
        <table className="table">
          <thead>
            <tr>
              <th style={{ paddingLeft: 24 }}>name</th>
              <th>archetype <HelpHint term="archetype" def={GLOSSARY.archetype} /></th>
              <th>status <HelpHint term="status" def={GLOSSARY.ascent} /></th>
              <th>baseline → best <HelpHint term="best" def={GLOSSARY.best} /></th>
              <th style={{ textAlign: "right" }}>Δ <HelpHint term="delta" def={GLOSSARY.delta} /></th>
              <th style={{ textAlign: "right" }}>iter <HelpHint term="iter" def={GLOSSARY.iter} /></th>
              <th>started</th>
              <th>trend <HelpHint term="trend" def={GLOSSARY.trend} /></th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 && (
              <tr>
                <td colSpan={8} style={{ textAlign: "center", padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}>
                  no active runs match the current filter
                </td>
              </tr>
            )}
            {filtered.map((l) => (
              <tr key={l.id} onClick={() => navigate("/runs/sim/loop")}>
                <td style={{ paddingLeft: 24 }}>
                  <div className="name-cell">
                    <span className="glyph">{ARCHETYPE_GLYPH[l.agent_archetype]}</span>
                    <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                      <span style={{ color: "var(--color-text-primary)" }}>{l.name ?? l.id}</span>
                      <span style={{ color: "var(--color-text-faint)", fontSize: 10 }}>
                        {l.id}
                      </span>
                    </div>
                  </div>
                </td>
                <td style={{ color: "var(--color-text-secondary)" }}>{l.agent_archetype}</td>
                <td>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <StatusDot status={l.status as LoopStatus} />
                    <span style={{ color: "var(--color-text-secondary)" }}>{l.status}</span>
                  </span>
                </td>
                <td style={{ color: "var(--color-text-secondary)" }}>
                  {l.baseline_score.toFixed(2)}{" "}
                  <span style={{ color: "var(--color-text-faint)" }}>→</span>{" "}
                  <span style={{ color: "var(--color-text-primary)" }}>
                    <AnimatedNumber value={l.best_score} format={(n) => n.toFixed(2)} duration={400} />
                  </span>
                </td>
                <td
                  style={{ textAlign: "right" }}
                  className={l.delta >= 0 ? "delta-pos" : "delta-neg"}
                >
                  {l.delta >= 0 ? "+" : ""}
                  <AnimatedNumber value={l.delta} format={(n) => n.toFixed(2)} duration={400} />
                </td>
                <td style={{ textAlign: "right", color: "var(--color-text-secondary)" }}>
                  <AnimatedNumber value={l.iters} format={(n) => Math.round(n).toString()} duration={400} />
                </td>
                <td style={{ color: "var(--color-text-muted)" }}>
                  {elapsedLabel(l.started_at)} ago
                </td>
                <td>
                  <Sparkline
                    values={l.score_by_layer.length > 0 ? l.score_by_layer : [l.baseline_score, l.best_score]}
                    stroke={l.delta >= 0 ? "var(--color-mint)" : "var(--color-status-rejected)"}
                    w={70}
                    h={20}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
