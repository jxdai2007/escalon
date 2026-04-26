// Home — entry: title + lede + CTA + pipeline + references
// Route: /

import { Link } from "react-router-dom";
import AppHeader from "@/components/AppHeader";

// Tree backdrop — winnowing search forming left → right behind the hero text.
// Each layer fans 3 candidates from the prior winner; 2 die, 1 advances with a score.
// Final winner pulses on the right. ~7s cycle, opacity 0.3 via .tree-backdrop wrapper.
function TreeBackdrop() {
  return (
    <svg
      className="tree-backdrop"
      viewBox="0 0 720 320"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      <circle className="tb-root" cx="20" cy="160" r="4" />

      <g className="tb-l1">
        <line className="tb-edge tb-edge-loser"  x1="20" y1="160" x2="180" y2="40" />
        <line className="tb-edge tb-edge-winner" x1="20" y1="160" x2="180" y2="100" />
        <line className="tb-edge tb-edge-loser"  x1="20" y1="160" x2="180" y2="220" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="40"  r="3" />
        <circle className="tb-node tb-node-winner" cx="180" cy="100" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="180" cy="220" r="3" />
        <text className="tb-score" x="195" y="95">0.55</text>
      </g>

      <g className="tb-l2">
        <line className="tb-edge tb-edge-loser"  x1="180" y1="100" x2="340" y2="40" />
        <line className="tb-edge tb-edge-loser"  x1="180" y1="100" x2="340" y2="120" />
        <line className="tb-edge tb-edge-winner" x1="180" y1="100" x2="340" y2="190" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="40"  r="3" />
        <circle className="tb-node tb-node-loser"  cx="340" cy="120" r="3" />
        <circle className="tb-node tb-node-winner" cx="340" cy="190" r="4.5" />
        <text className="tb-score" x="355" y="185">0.61</text>
      </g>

      <g className="tb-l3">
        <line className="tb-edge tb-edge-loser"  x1="340" y1="190" x2="500" y2="240" />
        <line className="tb-edge tb-edge-winner" x1="340" y1="190" x2="500" y2="100" />
        <line className="tb-edge tb-edge-loser"  x1="340" y1="190" x2="500" y2="280" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="240" r="3" />
        <circle className="tb-node tb-node-winner" cx="500" cy="100" r="4.5" />
        <circle className="tb-node tb-node-loser"  cx="500" cy="280" r="3" />
        <text className="tb-score" x="515" y="95">0.68</text>
      </g>

      <g className="tb-l4">
        <line className="tb-edge tb-edge-winner" x1="500" y1="100" x2="660" y2="160" />
        <circle className="tb-node-final" cx="660" cy="160" r="6" />
        <circle className="tb-node-final-glow" cx="660" cy="160" r="11" />
        <text className="tb-score tb-score-final" x="678" y="156">0.72</text>
      </g>
    </svg>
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
          <h1 className="home-title">escalon</h1>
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
