// Design-iteration sandbox for the /runs (live loops list) screen.
// No backend required — all data is mocked and auto-updates.
// Route: /runs/sim

import { useState, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber, HelpHint, Sparkline, StatusDot } from "@/components/primitives";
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

  // Ticker to animate numbers forward, simulating live updates
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 3_000);
    return () => clearInterval(id);
  }, []);

  // Mutate mock data slightly each tick so AnimatedNumber has something to animate
  const loops: LoopListEntry[] = MOCK_LOOP_LIST.map((l, i) => ({
    ...l,
    iters: l.iters + tick * (i === 2 ? 0 : 1),
    tokens_total: (l.tokens_total ?? 0) + tick * (i === 0 ? 800 : i === 1 ? 2_400 : 0),
    cost_usd: +(((l.cost_usd ?? 0) + tick * (i === 0 ? 0.003 : i === 1 ? 0.009 : 0)).toFixed(3)),
    best_score: +(Math.min(1, l.best_score + tick * (i === 0 ? 0.002 : i === 1 ? 0.001 : 0)).toFixed(3)),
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
  const avgUplift = (loops.reduce((s, l) => s + l.delta, 0) / loops.length).toFixed(2);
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
          <span className="sim-badge">
            sim · <Link className="btn-ghost" to="/runs/sim/loop">open loop viewer</Link>
          </span>
        }
      />

      <div className="real-page">
        {/* KPI bar */}
        <div className="runs-kpi-bar">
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
            <div className="label">avg uplift <HelpHint term="avg uplift" def={GLOSSARY.delta} /></div>
            <div className="value">
              {Number(avgUplift) > 0 ? "+" : ""}
              <AnimatedNumber value={Number(avgUplift)} format={(n) => n.toFixed(2)} />
              {" "}<span className="unit">rubric Δ</span>
            </div>
            <div className="delta" style={{ color: "var(--color-text-muted)" }}>across {loops.length} runs</div>
          </div>

          <div className="stat">
            <div className="label">best run <HelpHint term="best run" def="run with the largest positive Δ." /></div>
            <div className="value" style={{ color: bestLoop && bestLoop.delta > 0 ? "var(--color-mint)" : undefined }}>
              +<AnimatedNumber value={bestLoop?.delta ?? 0} format={(n) => n.toFixed(2)} />
              {" "}<span className="unit">rubric Δ</span>
            </div>
            <div className="delta" style={{ color: "var(--color-text-muted)" }}>
              {bestLoop?.name ?? ""} · {positiveCount}/{loops.length} positive
            </div>
          </div>

          <div className="stat">
            <div className="label">total iters <HelpHint term="total iters" def={GLOSSARY.iter} /></div>
            <div className="value">
              <AnimatedNumber value={totalIters} format={(n) => Math.round(n).toString()} duration={600} />
            </div>
            <div className="delta" style={{ color: "var(--color-text-muted)" }}>across {loops.length} active runs</div>
          </div>

          <div className="stat">
            <div className="label">total cost</div>
            <div className="value">
              <AnimatedNumber value={totalCostUsd} format={(n) => fmtUsd(n)} duration={600} />
            </div>
            <div className="delta" style={{ color: "var(--color-text-muted)" }}>
              {fmtTokens(totalTokens)} tok
            </div>
          </div>
        </div>

        {/* Filter + search bar */}
        <div className="runs-filter-bar">
          <div className="filter-chips">
            {FILTERS.map((f) => (
              <button
                key={f}
                type="button"
                className={`chip${filter === f ? " chip--active" : ""}`}
                onClick={() => setFilter(f)}
              >
                {f} <span className="chip-count">{counts[f]}</span>
              </button>
            ))}
          </div>
          <input
            className="runs-search"
            type="search"
            placeholder="filter by name or archetype"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {/* Loop table */}
        <table className="runs-table">
          <thead>
            <tr>
              <th>name</th>
              <th>arch</th>
              <th>status</th>
              <th>baseline</th>
              <th>best</th>
              <th>Δ</th>
              <th>iters</th>
              <th>layers</th>
              <th>trend</th>
              <th>cost</th>
              <th>elapsed</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((l) => (
              <tr
                key={l.id}
                className="run-row"
                onClick={() => navigate(`/runs/sim/loop`)}
                style={{ cursor: "pointer" }}
              >
                <td className="run-name">
                  <span className="run-name-text">{l.name ?? l.id}</span>
                </td>
                <td>
                  <span title={l.agent_archetype}>{ARCHETYPE_GLYPH[l.agent_archetype] ?? "?"}</span>
                </td>
                <td>
                  <StatusDot status={l.status as LoopStatus} />
                </td>
                <td className="num">{l.baseline_score.toFixed(3)}</td>
                <td className="num" style={{ color: "var(--color-mint)" }}>
                  <AnimatedNumber value={l.best_score} format={(n) => n.toFixed(3)} duration={500} />
                </td>
                <td className="num" style={{ color: l.delta > 0 ? "var(--color-mint)" : "var(--color-status-rejected)" }}>
                  {l.delta > 0 ? "+" : ""}
                  <AnimatedNumber value={l.delta} format={(n) => n.toFixed(3)} duration={500} />
                </td>
                <td className="num">
                  <AnimatedNumber value={l.iters} format={(n) => Math.round(n).toString()} duration={400} />
                </td>
                <td className="num">{l.layers}</td>
                <td>
                  <Sparkline values={l.score_by_layer} w={64} h={20} />
                </td>
                <td className="num">{l.cost_usd != null ? fmtUsd(l.cost_usd) : "—"}</td>
                <td className="muted">{elapsedLabel(l.started_at)}</td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={11} style={{ textAlign: "center", padding: "2rem", color: "var(--color-text-muted)" }}>
                  no active runs match the current filter
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </main>
  );
}
