import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber, HelpHint, Kbd, Sparkline, StatusDot } from "@/components/primitives";
import { api } from "@/lib/api";
import { ARCHETYPE_GLYPH, GLOSSARY } from "@/lib/escalon-data";
import type { LoopListEntry, LoopStatus } from "@/lib/types";
import { useUIStore } from "@/store/useUIStore";
import { fmtTokens, fmtUsd } from "@/components/viewer/MetricsBanner.format";

const LIVE_STATUSES: LoopStatus[] = ["running", "plateau"];
const FILTERS: (LoopStatus | "all")[] = ["all", "running", "plateau"];

export default function RunsList() {
  const navigate = useNavigate();
  const pushRecent = useUIStore((s) => s.pushRecentLoop);
  const [filter, setFilter] = useState<LoopStatus | "all">("all");
  const [search, setSearch] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["loops"],
    queryFn: () => api.listLoops({ limit: 100 }),
    refetchInterval: 3_000,
  });

  const allLoops = data?.loops ?? [];
  // Client-side filter to live statuses
  const loops = allLoops.filter((l) => LIVE_STATUSES.includes(l.status as LoopStatus));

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
  // Metric atoms — cost_usd and token totals are not yet on LoopListEntry;
  // cast via unknown to avoid TS error while preserving runtime 0 fallback.
  const totalCostUsd = loops.reduce((s, l) => s + ((l as unknown as { cost_usd?: number }).cost_usd ?? 0), 0);
  const totalTokens = loops.reduce((s, l) => s + ((l as unknown as { tokens_total?: number }).tokens_total ?? 0), 0);
  const bestLoop = loops.reduce<LoopListEntry | null>(
    (a, b) => (!a || b.delta > a.delta ? b : a),
    null,
  );

  const hasLoops = loops.length > 0;

  const onRowClick = (l: LoopListEntry) => {
    pushRecent(l.id);
    navigate(`/loops/${l.id}`);
  };

  return (
    <main className="main">
      <AppHeader
        crumbs={["workspace", "runs"]}
        right={
          <Link className="btn-ghost" to="/loops/new">
            <svg width="10" height="10" viewBox="0 0 12 12" fill="none">
              <path d="M6 2v8M2 6h8" stroke="currentColor" strokeLinecap="round"/>
            </svg>
            new loop
          </Link>
        }
      />

      {hasLoops && (
        <div className="stats">
          <div className="stat">
            <div className="label">active runs <HelpHint term="active runs" def="runs currently in running status. polled every 3s."/></div>
            <div className="value">
              <AnimatedNumber value={running} format={(n) => Math.round(n).toString()} duration={400}/>
              {" "}<span className="unit">/ {loops.length} total</span>
            </div>
            <div className="delta" style={{color: running > 0 ? "var(--color-status-running)" : "var(--color-text-muted)"}}>
              {running > 0 ? "● running now" : "○ all idle"}
            </div>
          </div>
          <div className="stat">
            <div className="label">avg uplift <HelpHint term="avg uplift" def="mean rubric Δ (best - baseline) across all runs in scope. negative means net regression."/></div>
            <div className="value">
              {Number(avgUplift) > 0 ? "+" : ""}
              <AnimatedNumber value={Number(avgUplift)} format={(n) => n.toFixed(2)}/>
              {" "}<span className="unit">rubric Δ</span>
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>across {loops.length} run{loops.length === 1 ? "" : "s"}</div>
          </div>
          <div className="stat">
            <div className="label">best run <HelpHint term="best run" def="run with the largest positive Δ. click row in the table to inspect lineage."/></div>
            <div className="value" style={{color: bestLoop && bestLoop.delta > 0 ? "var(--color-mint)" : "var(--color-text-primary)"}}>
              {bestLoop ? (bestLoop.delta >= 0 ? "+" : "") : ""}
              <AnimatedNumber value={bestLoop?.delta ?? 0} format={(n) => n.toFixed(2)}/>
              {" "}
              <span className="unit">rubric Δ</span>
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>
              {bestLoop?.name ? `${bestLoop.name} · ` : ""}{positiveCount}/{loops.length} positive
            </div>
          </div>
          <div className="stat">
            <div className="label">total iters <HelpHint term="total iters" def={GLOSSARY.iter}/></div>
            <div className="value">
              <AnimatedNumber value={totalIters} format={(n) => Math.round(n).toLocaleString()} duration={500}/>
              {" "}<span className="unit">across runs</span>
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>live</div>
          </div>
          <div className="stat">
            <div className="label">total cost <HelpHint term="total cost" def="sum of model cost (USD) across all active runs"/></div>
            <div className="value">
              {fmtUsd(totalCostUsd)}
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>LLM spend</div>
          </div>
          <div className="stat">
            <div className="label">total tokens <HelpHint term="total tokens" def="sum of in+out tokens across all active runs"/></div>
            <div className="value">
              {fmtTokens(totalTokens)}
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>in + out</div>
          </div>
        </div>
      )}

      <div className="toolbar">
        <div className="filters">
          {FILTERS.map((f) => (
            <button
              key={f}
              className={`filter-chip ${filter === f ? "active" : ""}`}
              onClick={() => setFilter(f)}
            >
              {f} <span style={{color: "var(--color-text-faint)", marginLeft: 4}}>{counts[f] ?? 0}</span>
            </button>
          ))}
        </div>
        <div className="search">
          <svg width="11" height="11" viewBox="0 0 12 12" fill="none"><circle cx="5" cy="5" r="3.5" stroke="currentColor"/><path d="M7.5 7.5l2.5 2.5" stroke="currentColor" strokeLinecap="round"/></svg>
          <input
            placeholder="search by name, archetype…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Kbd>/</Kbd>
        </div>
      </div>

      <div style={{flex: 1, overflow: "auto"}}>
        <table className="table">
          <thead>
            <tr>
              <th style={{paddingLeft: 24}}>name</th>
              <th>archetype <HelpHint term="archetype" def={GLOSSARY.archetype}/></th>
              <th>status <HelpHint term="status" def={GLOSSARY.ascent}/></th>
              <th>baseline → best <HelpHint term="best" def={GLOSSARY.best}/></th>
              <th style={{textAlign: "right"}}>Δ <HelpHint term="delta" def={GLOSSARY.delta}/></th>
              <th style={{textAlign: "right"}}>iter <HelpHint term="iter" def={GLOSSARY.iter}/></th>
              <th>started</th>
              <th>trend <HelpHint term="trend" def={GLOSSARY.trend}/></th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
                loading runs…
              </td></tr>
            )}
            {error && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)"}}>
                error fetching runs · is the api running?
              </td></tr>
            )}
            {!isLoading && !error && filtered.length === 0 && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
                no live runs — <Link to="/loops/new" className="link">create one</Link>
              </td></tr>
            )}
            {filtered.map((l) => (
              <tr
                key={l.id}
                onClick={() => onRowClick(l)}
              >
                <td style={{paddingLeft: 24}}>
                  <div className="name-cell">
                    <span className="glyph">{ARCHETYPE_GLYPH[l.agent_archetype]}</span>
                    <div style={{display: "flex", flexDirection: "column", gap: 2}}>
                      <span style={{color: "var(--color-text-primary)"}}>{l.name ?? l.id}</span>
                      <span style={{color: "var(--color-text-faint)", fontSize: 10}}>
                        {l.id}{l.halt_reason ? ` · ${l.halt_reason}` : ""}
                      </span>
                    </div>
                  </div>
                </td>
                <td style={{color: "var(--color-text-secondary)"}}>{l.agent_archetype}</td>
                <td>
                  <span style={{display: "inline-flex", alignItems: "center", gap: 6}}>
                    <StatusDot status={l.status}/>
                    <span style={{color: "var(--color-text-secondary)"}}>{l.status}</span>
                  </span>
                </td>
                <td style={{color: "var(--color-text-secondary)"}}>
                  {l.baseline_score.toFixed(2)} <span style={{color: "var(--color-text-faint)"}}>→</span>{" "}
                  <span style={{color: "var(--color-text-primary)"}}>{l.best_score.toFixed(2)}</span>
                </td>
                <td style={{textAlign: "right"}} className={l.delta >= 0 ? "delta-pos" : "delta-neg"}>
                  {l.delta >= 0 ? "+" : ""}{l.delta.toFixed(2)}
                </td>
                <td style={{textAlign: "right", color: "var(--color-text-secondary)"}}>{l.iters}</td>
                <td style={{color: "var(--color-text-muted)"}}>
                  {new Date(l.started_at).toLocaleString()}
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
