import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber, HelpHint, Kbd, Sparkline, StatusDot } from "@/components/primitives";
import { api } from "@/lib/api";
import { ARCHETYPE_GLYPH, GLOSSARY } from "@/lib/escalon-data";
import type { LoopListEntry, LoopStatus } from "@/lib/types";
import { useUIStore } from "@/store/useUIStore";

// Tree-form backdrop: two layered lineage trees, optimal path lights mint
// left to right with delta-score labels. Decorative; sits behind the title.
function HeroTreesBackdrop() {
  // Background nodes — three rows, hairline edges, faint
  const bgNodes: { x: number; y: number }[] = [
    { x: 60, y: 110 }, { x: 60, y: 200 }, { x: 60, y: 290 },
    { x: 220, y: 60 }, { x: 220, y: 160 }, { x: 220, y: 250 }, { x: 220, y: 340 },
    { x: 380, y: 100 }, { x: 380, y: 200 }, { x: 380, y: 300 },
    { x: 540, y: 60 }, { x: 540, y: 160 }, { x: 540, y: 260 }, { x: 540, y: 340 },
    { x: 700, y: 110 }, { x: 700, y: 220 }, { x: 700, y: 320 },
    { x: 860, y: 70 },  { x: 860, y: 180 }, { x: 860, y: 290 },
    { x: 1020, y: 110 },{ x: 1020, y: 230 },
  ];
  const bgEdges = [
    [0, 4], [1, 4], [1, 5], [2, 5], [2, 6],
    [3, 7], [4, 7], [4, 8], [5, 8], [5, 9], [6, 9],
    [7, 10], [7, 11], [8, 11], [8, 12], [9, 12], [9, 13],
    [10, 14], [11, 14], [11, 15], [12, 15], [12, 16], [13, 16],
    [14, 17], [15, 17], [15, 18], [16, 18], [16, 19],
    [17, 20], [18, 20], [18, 21], [19, 21],
  ] as const;

  // Optimal path — mint sweep, score labels along the way
  const path = [
    { x: 60,   y: 200, label: null },
    { x: 220,  y: 160, label: null },
    { x: 380,  y: 200, label: "0.55" },
    { x: 540,  y: 160, label: "0.61" },
    { x: 700,  y: 110, label: "0.68" },
    { x: 860,  y: 70,  label: "0.69" },
    { x: 1020, y: 110, label: null },
  ];
  const pathD = path
    .map((p, i) => (i === 0 ? `M ${p.x} ${p.y}` : `L ${p.x} ${p.y}`))
    .join(" ");

  return (
    <svg
      className="hero-trees"
      viewBox="0 0 1080 400"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      {/* background lineage (faint) */}
      {bgEdges.map(([a, b], i) => (
        <line
          key={`e-${i}`}
          x1={bgNodes[a].x} y1={bgNodes[a].y}
          x2={bgNodes[b].x} y2={bgNodes[b].y}
          stroke="var(--color-border-strong)"
          strokeOpacity="0.35"
          strokeWidth="1"
        />
      ))}
      {bgNodes.map((n, i) => (
        <circle
          key={`n-${i}`}
          cx={n.x} cy={n.y} r="4"
          fill="var(--color-bg)"
          stroke="var(--color-border-strong)"
          strokeWidth="1"
          opacity="0.5"
        />
      ))}

      {/* optimal path — mint draw-on, looping */}
      <path
        d={pathD}
        fill="none"
        stroke="var(--color-mint)"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeOpacity="0.85"
        className="hero-path"
      />
      {path.map((p, i) =>
        p.label ? (
          <g key={`pl-${i}`} className="hero-path-node" style={{ animationDelay: `${i * 0.35}s` }}>
            <circle cx={p.x} cy={p.y} r="5" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.4"/>
            <text
              x={p.x + 12}
              y={p.y - 10}
              fill="var(--color-mint)"
              fontFamily="JetBrains Mono, monospace"
              fontSize="13"
              letterSpacing="0.04em"
            >
              {p.label}
            </text>
          </g>
        ) : (
          <circle
            key={`pn-${i}`}
            cx={p.x} cy={p.y} r="4"
            fill="var(--color-bg)"
            stroke="var(--color-mint)"
            strokeOpacity="0.7"
            strokeWidth="1.2"
          />
        ),
      )}
    </svg>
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
  const positiveCount = loops.filter((l) => l.delta > 0).length;
  const avgUplift = loops.length
    ? (loops.reduce((s, l) => s + l.delta, 0) / loops.length).toFixed(2)
    : "0";
  const totalIters = loops.reduce((s, l) => s + l.iters, 0);
  const bestLoop = loops.reduce<LoopListEntry | null>(
    (a, b) => (!a || b.delta > a.delta ? b : a),
    null,
  );

  const isEmpty = !isLoading && !error && loops.length === 0;
  const hasLoops = loops.length > 0;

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
        <svg className="hero-trees" viewBox="0 0 1080 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          {/* root */}
          <circle cx="40" cy="200" r="5" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.4"/>
          {/* L1 — 5 candidates from root, only middle advances */}
          <line x1="40" y1="200" x2="200" y2="60" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0s"}}/>
          <line x1="40" y1="200" x2="200" y2="130" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.05s"}}/>
          <line x1="40" y1="200" x2="200" y2="270" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.1s"}}/>
          <line x1="40" y1="200" x2="200" y2="340" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.15s"}}/>
          <line x1="40" y1="200" x2="200" y2="200" className="t3-edge t3-mint" strokeLinecap="round" style={{animationDelay: "0.05s"}}/>
          <circle cx="200" cy="60" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "0.4s"}}/>
          <circle cx="200" cy="130" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "0.4s"}}/>
          <circle cx="200" cy="270" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "0.4s"}}/>
          <circle cx="200" cy="340" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "0.4s"}}/>
          <g className="t3-winner" style={{animationDelay: "0.5s"}}>
            <circle cx="200" cy="200" r="4" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.4"/>
            <text x="212" y="194" fill="var(--color-mint)" fontFamily="JetBrains Mono, monospace" fontSize="11">0.55</text>
          </g>
          {/* L2 — 4 candidates from L1 winner */}
          <line x1="200" y1="200" x2="380" y2="100" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.6s"}}/>
          <line x1="200" y1="200" x2="380" y2="280" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.7s"}}/>
          <line x1="200" y1="200" x2="380" y2="220" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "0.65s"}}/>
          <line x1="200" y1="200" x2="380" y2="160" className="t3-edge t3-mint" strokeLinecap="round" style={{animationDelay: "0.6s"}}/>
          <circle cx="380" cy="100" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "1.0s"}}/>
          <circle cx="380" cy="220" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "1.0s"}}/>
          <circle cx="380" cy="280" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "1.0s"}}/>
          <g className="t3-winner" style={{animationDelay: "1.1s"}}>
            <circle cx="380" cy="160" r="4" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.4"/>
            <text x="392" y="154" fill="var(--color-mint)" fontFamily="JetBrains Mono, monospace" fontSize="11">0.61</text>
          </g>
          {/* L3 — 3 candidates */}
          <line x1="380" y1="160" x2="560" y2="100" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "1.2s"}}/>
          <line x1="380" y1="160" x2="560" y2="200" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "1.25s"}}/>
          <line x1="380" y1="160" x2="560" y2="130" className="t3-edge t3-mint" strokeLinecap="round" style={{animationDelay: "1.2s"}}/>
          <circle cx="560" cy="100" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "1.55s"}}/>
          <circle cx="560" cy="200" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "1.55s"}}/>
          <g className="t3-winner" style={{animationDelay: "1.65s"}}>
            <circle cx="560" cy="130" r="4" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.4"/>
            <text x="572" y="124" fill="var(--color-mint)" fontFamily="JetBrains Mono, monospace" fontSize="11">0.68</text>
          </g>
          {/* L4 — 2 candidates */}
          <line x1="560" y1="130" x2="740" y2="80" className="t3-edge t3-rose" strokeLinecap="round" style={{animationDelay: "1.75s"}}/>
          <line x1="560" y1="130" x2="740" y2="110" className="t3-edge t3-mint" strokeLinecap="round" style={{animationDelay: "1.75s"}}/>
          <circle cx="740" cy="80" r="3" fill="var(--color-bg)" stroke="var(--color-text-faint)" strokeWidth="1" className="t3-loser" style={{animationDelay: "2.0s"}}/>
          {/* final winner */}
          <g className="t3-score" style={{animationDelay: "2.1s"}}>
            <circle cx="740" cy="110" r="6" fill="var(--color-bg)" stroke="var(--color-mint)" strokeWidth="1.6"/>
            <circle cx="740" cy="110" r="11" fill="none" stroke="var(--color-mint)" strokeOpacity="0.4" strokeWidth="1"/>
            <text x="754" y="103" fill="var(--color-mint)" fontFamily="JetBrains Mono, monospace" fontSize="13" fontWeight="500">0.69</text>
          </g>
        </svg>
        <div className="hero-eyebrow"><span className="bracket">[</span><span>Escalon is an agent lab</span><span className="bracket">]</span></div>
        <h1 className="hero-title">
          <span className="hero-stage"><span className="bracket-wrap">[</span>classify<span className="bracket-wrap">]</span></span>
          <span className="hero-sep">·</span>
          <span className="hero-stage"><span className="bracket-wrap">[</span>diagnose<span className="bracket-wrap">]</span></span>
          <span className="hero-sep">·</span>
          <span className="hero-stage"><span className="bracket-wrap">[</span>iterate<span className="bracket-wrap">]</span></span>
        </h1>
        <p className="hero-tagline">auto-optimizer for llm agents</p>
        <p className="hero-sub">
          drop in any agent. Escalon classifies its archetype, diagnoses where it's failing, and auto-picks 2 to 3 optimization strategies most likely to win, runs them in parallel, returns the winner.
        </p>
        {isEmpty && (
          <div style={{marginTop: 22, display: "flex", gap: 10, position: "relative", zIndex: 2}}>
            <Link className="btn-primary" to="/loops/new" style={{padding: "8px 14px"}}>create first loop</Link>
            <Link className="btn-ghost" to="/sim/coder" style={{padding: "8px 14px"}}>try the demo</Link>
          </div>
        )}
      </div>


      {hasLoops && (
        <div className="stats">
          <div className="stat">
            <div className="label">active loops <HelpHint term="active loops" def="loops currently in running status. polled every 3s."/></div>
            <div className="value">
              <AnimatedNumber value={running} format={(n) => Math.round(n).toString()} duration={400}/>
              {" "}<span className="unit">/ {loops.length} total</span>
            </div>
            <div className="delta" style={{color: running > 0 ? "var(--color-status-running)" : "var(--color-text-muted)"}}>
              {running > 0 ? "● running now" : "○ all idle"}
            </div>
          </div>
          <div className="stat">
            <div className="label">avg uplift <HelpHint term="avg uplift" def="mean rubric Δ (best - baseline) across all loops in scope. negative means net regression."/></div>
            <div className="value">
              {Number(avgUplift) > 0 ? "+" : ""}
              <AnimatedNumber value={Number(avgUplift)} format={(n) => n.toFixed(2)}/>
              {" "}<span className="unit">rubric Δ</span>
            </div>
            <div className="delta" style={{color: "var(--color-text-muted)"}}>across {loops.length} loop{loops.length === 1 ? "" : "s"}</div>
          </div>
          <div className="stat">
            <div className="label">best run <HelpHint term="best run" def="loop with the largest positive Δ. click row in the table to inspect lineage."/></div>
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
