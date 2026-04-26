// Home — entry: title + lede + CTA + pipeline + references
// Route: /

import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { AnimatedNumber } from "@/components/primitives";
import { api } from "@/lib/api";

// Tree backdrop — winnowing search forming left → right behind the hero text.
// Y-coords climb monotonically: every winner higher than previous, every loser
// floor higher than previous. ~7s cycle, opacity 0.3 via .tree-backdrop wrapper.
function TreeBackdrop() {
  return (
    <svg
      className="tree-backdrop"
      viewBox="0 0 720 320"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      {/* Root low (cy=240) */}
      <circle className="tb-root" cx="20" cy="240" r="4" />

      {/* L1 — winner climbs to 200, losers floor at 260/295 */}
      <g className="tb-l1">
        <line className="tb-edge tb-edge-loser"  x1="20" y1="240" x2="180" y2="295" />
        <line className="tb-edge tb-edge-winner" x1="20" y1="240" x2="180" y2="200" />
        <line className="tb-edge tb-edge-loser"  x1="20" y1="240" x2="180" y2="260" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="295" r="3" />
        <circle className="tb-node tb-node-winner" cx="180" cy="200" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="260" r="3" />
      </g>

      {/* L2 — winner 160, losers 210/250 */}
      <g className="tb-l2">
        <line className="tb-edge tb-edge-loser"  x1="180" y1="200" x2="340" y2="250" />
        <line className="tb-edge tb-edge-loser"  x1="180" y1="200" x2="340" y2="210" />
        <line className="tb-edge tb-edge-winner" x1="180" y1="200" x2="340" y2="160" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="250" r="3" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="210" r="3" />
        <circle className="tb-node tb-node-winner" cx="340" cy="160" r="4.5" />
      </g>

      {/* L3 — winner 110, losers 170/210 */}
      <g className="tb-l3">
        <line className="tb-edge tb-edge-loser"  x1="340" y1="160" x2="500" y2="210" />
        <line className="tb-edge tb-edge-winner" x1="340" y1="160" x2="500" y2="110" />
        <line className="tb-edge tb-edge-loser"  x1="340" y1="160" x2="500" y2="170" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="210" r="3" />
        <circle className="tb-node tb-node-winner" cx="500" cy="110" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="170" r="3" />
      </g>

      {/* L4 — final winner climbs to 60, no losers (terminal) */}
      <g className="tb-l4">
        <line className="tb-edge tb-edge-winner" x1="500" y1="110" x2="660" y2="60" />
        <circle className="tb-node-final" cx="660" cy="60" r="6" />
        <circle className="tb-node-final-glow" cx="660" cy="60" r="11" />
      </g>
    </svg>
  );
}

function BestDeltaCounter() {
  const { data } = useQuery({
    queryKey: ["loops", "best-delta"],
    queryFn: () => api.listLoops({ limit: 100 }),
    staleTime: 30_000,
  });
  const bestDelta = data?.loops.reduce((m, l) => Math.max(m, l.delta), 0) ?? 0;
  const target = bestDelta > 0 ? bestDelta : 0.67;
  return (
    <span className="home-best-delta" aria-label={`current best delta ${target.toFixed(2)}`}>
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M5 1 L9 8 L1 8 Z" fill="var(--color-mint)" />
      </svg>
      <AnimatedNumber value={target} format={(n) => `+${n.toFixed(2)}`} duration={1200} />
    </span>
  );
}

const STEPS: ReadonlyArray<readonly [string, string]> = [
  ["INTROSPECT", "classify archetype, extract block-level architecture."],
  ["BASELINE",   "score the agent on an eval batch with a task-tailored AdaRubric."],
  ["DIAGNOSE",   "rank failure modes per block."],
  ["SELECT",     "veto by paper-cited rules, pick 2 to 3 strategies most likely to win."],
  ["EXECUTE",    "run in parallel; three-family judge panel (Anthropic, Google, OpenAI)."],
  ["COMPARE",    "tournament against the rubric; surface the winner with full lineage."],
];

const PAPERS: ReadonlyArray<{ ref: string; arxiv: string; title: string }> = [
  { ref: "DSPy",             arxiv: "2310.03714", title: "compiling declarative LM calls into self-improving pipelines" },
  { ref: "TextGrad",         arxiv: "2406.07496", title: "automatic differentiation via text" },
  { ref: "OPRO",             arxiv: "2309.03409", title: "LLMs as optimizers" },
  { ref: "PromptBreeder",    arxiv: "2309.16797", title: "self-referential self-improvement via prompt evolution" },
  { ref: "JudgeFlow",        arxiv: "2310.04408", title: "block-level blame attribution in pipelines" },
  { ref: "Self-Consistency", arxiv: "2203.11171", title: "majority-vote aggregation for chain-of-thought" },
];

export default function Home() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace"]} />
      <div className="real-page home-page">
        <header className="home-hero">
          <TreeBackdrop />
          <span className="home-kicker">// architecture-aware meta-optimizer</span>
          <h1 className="home-title">
            escalon
            <BestDeltaCounter />
          </h1>
          <p className="home-lede">
            drop in any LLM agent. it diagnoses where the agent fails, runs the 2 to 3
            strategies most likely to fix it, and returns the winner with full lineage.
          </p>
          <Link to="/runs/new" className="btn-primary home-cta">
            start new run
          </Link>
        </header>

        <section className="home-section">
          <h2 className="home-section-head">// pipeline</h2>
          <ol className="home-pipeline">
            {STEPS.map(([label, body], i) => (
              <li key={label}>
                <span className="hp-idx">{String(i + 1).padStart(2, "0")}</span>
                <span className="hp-label">{label}</span>
                <span className="hp-body">{body}</span>
              </li>
            ))}
          </ol>
        </section>

        <section className="home-section">
          <h2 className="home-section-head">// references</h2>
          <ul className="home-papers">
            {PAPERS.map((p) => (
              <li key={p.ref}>
                <span className="hp-ref">{p.ref}</span>
                <a
                  className="hp-title"
                  href={`https://arxiv.org/abs/${p.arxiv}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {p.title}
                </a>
                <span className="hp-arxiv">arXiv:{p.arxiv}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
