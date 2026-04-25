import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Kbd, Pill, Sparkline, StatusDot } from "@/components/primitives";
import { api } from "@/lib/api";
import { ARCHETYPE_GLYPH } from "@/lib/gamma-data";
import { strategyDisplay, type LoopListEntry, type LoopStatus } from "@/lib/types";
import { useUIStore } from "@/store/useUIStore";

const HERO_ASCII_LINES = [
  "                                                                              ",
  "                              .  .  .   :   :   :   .  .                     ",
  "                          .  :  : :: :: ::: ::: :: :: :  :  .                 ",
  "                      .  : :: :: ::: :::====:::====::: ::: :: :  .            ",
  "                   . :: :: ::====:::====+++++====+++++====::: :: :: .         ",
  "                 :: :: :::====+++++#####+++++#####+++++=====::: :: ::         ",
  "               :: ::====+++++#####@@@@@@@@@@@@@@@@@@@@#####+++++====:: ::      ",
  "             ::====+++++######@@@@@@@@@@@@@@@@@@@@@@@@@@@@######+++++====::    ",
  "           ::====++++######@@@@@@@@@@%%%%%%%%%%%%@@@@@@@@@@@######+++++====::  ",
  "         ::====++++######@@@@@%%%%%%%%%%%%%%%%%%%%%%%%@@@@@######+++++=====::  ",
  "        ::===+++++######@@@@%%%%%%%%%%%%%%%%%%%%%%%%%%%%@@@@######+++++====:   ",
  "        ::===+++++######@@@@%%%%%%%   gamma   %%%%%%%%%%@@@@######+++++===::   ",
  "        ::====++++######@@@@@%%%%%%%%%%%%%%%%%%%%%%%%%%@@@@@######++++====::   ",
  "         ::===+++++######@@@@@@@%%%%%%%%%%%%%%%%%%%%@@@@@@@######+++++===::    ",
  "          ::====++++######@@@@@@@@@@%%%%%%%%%%%%%@@@@@@@@@@######++++====:     ",
  "            ::===+++++#######@@@@@@@@@@@@@@@@@@@@@@@@@@#######+++++===::       ",
  "              ::===++++#######@@@@@@@@@@@@@@@@@@@@@@@#######++++====::         ",
  "                ::====+++++#####@@@@@@@@@@@@@@@@@@#####++++++====::            ",
  "                  ::====++++++#####################+++++====::                 ",
  "                     ::====+++++++#############+++++++====::                   ",
  "                        ::=====+++++++++++++++++++=====::                      ",
  "                            ::=====+++++++++++=====::                          ",
  "                                ::==============::                             ",
  "                                                                               ",
];

function HeroAscii() {
  return (
    <div className="hero-ascii" aria-hidden="true">
      {HERO_ASCII_LINES.map((line, i) => <div key={i}>{line}</div>)}
    </div>
  );
}

const FILTERS: (LoopStatus | "all")[] = ["all", "running", "plateau", "halted"];

export default function LoopListPage() {
  const navigate = useNavigate();
  const pushRecent = useUIStore((s) => s.pushRecentLoop);
  const [filter, setFilter] = useState<LoopStatus | "all">("all");
  const [search, setSearch] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["loops"],
    queryFn: () => api.listLoops({ limit: 100 }),
    refetchInterval: 3_000,
  });

  const loops = data?.loops ?? [];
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
  const avgUplift = loops.length
    ? (loops.reduce((s, l) => s + l.delta, 0) / loops.length).toFixed(2)
    : "0";

  const onRowClick = (l: LoopListEntry) => {
    pushRecent(l.id);
    navigate(`/loops/${l.id}`);
  };

  return (
    <main className="main">
      <AppHeader
        crumbs={["workspace", "loops"]}
        right={
          <Link className="btn-ghost" to="/loops/new">
            <svg width="10" height="10" viewBox="0 0 12 12" fill="none">
              <path d="M6 2v8M2 6h8" stroke="currentColor" strokeLinecap="round"/>
            </svg>
            new loop
          </Link>
        }
      />

      <div className="hero-strip">
        <HeroAscii/>
        <div className="hero-eyebrow">
          <span className="bracket">[</span>
          <span>gamma is an agent lab</span>
          <span className="bracket">]</span>
        </div>
        <h1 className="hero-title">
          we&rsquo;re the makers of
          <span className="pun">
            <span className="bracket-wrap">[ </span>
            <span className="accent-word">meta-optimal</span>
            <span style={{
              fontSize: 22,
              color: "var(--color-text-secondary)",
              marginLeft: 14,
              letterSpacing: "0.04em",
              textTransform: "none",
              fontFamily: "var(--font-sans)",
              fontWeight: 400,
              verticalAlign: "middle",
            }}>
              the auto-optimizer for llm agents
            </span>
            <span className="bracket-wrap"> ]</span>
          </span>
        </h1>
        <p className="hero-sub">drop in any agent. gamma classifies its archetype, diagnoses where it&rsquo;s failing, and auto-picks 2&ndash;3 optimization strategies most likely to win &mdash; then runs them in parallel and returns the winner.</p>
      </div>

      <div className="stats">
        <div className="stat">
          <div className="label">active loops</div>
          <div className="value">{running} <span className="unit">/ {loops.length} total</span></div>
          <div className="delta" style={{color: "var(--color-status-running)"}}>● running now</div>
        </div>
        <div className="stat">
          <div className="label">avg uplift</div>
          <div className="value">{Number(avgUplift) > 0 ? "+" : ""}{avgUplift} <span className="unit">rubric Δ</span></div>
          <div className="delta">▲ live</div>
        </div>
        <div className="stat">
          <div className="label">selector accuracy</div>
          <div className="value">71% <span className="unit">strat-1 wins</span></div>
          <div className="delta">▲ 6% since v0.2</div>
        </div>
        <div className="stat">
          <div className="label">cost spent</div>
          <div className="value">$3.42 <span className="unit">/ $50 cap</span></div>
          <div className="delta" style={{color: "var(--color-text-muted)"}}>≈ 1,180 judge calls</div>
        </div>
      </div>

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
              <th>archetype</th>
              <th>status</th>
              <th>baseline → best</th>
              <th style={{textAlign: "right"}}>Δ</th>
              <th style={{textAlign: "right"}}>iter</th>
              <th>started</th>
              <th>trend</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
                loading loops…
              </td></tr>
            )}
            {error && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)"}}>
                error fetching loops · is the api running?
              </td></tr>
            )}
            {!isLoading && !error && filtered.length === 0 && (
              <tr><td colSpan={8} style={{textAlign: "center", padding: 40, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)"}}>
                no loops match — <Link to="/loops/new" className="link">create one</Link>
              </td></tr>
            )}
            {filtered.map((l, i) => (
              <tr
                key={l.id}
                className={i === 0 && filter === "all" && !search ? "highlight-row" : ""}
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
