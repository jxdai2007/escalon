// Home — hero + lede + CTA + How It Works + Papers
// Route: /

import { Link } from "react-router-dom";
import AppHeader from "@/components/AppHeader";

// Inline copy of HeroTreesBackdrop from LoopList.tsx. Local to this file only.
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

const PAPERS = [
  {
    ref: "DSPy",
    arxiv: "2310.03714",
    title: "DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines",
    note: "bootstrapping few-shot baseline",
  },
  {
    ref: "TextGrad",
    arxiv: "2406.07496",
    title: "TextGrad: Automatic 'Differentiation' via Text",
    note: "user-defined gradient graph",
  },
  {
    ref: "OPRO",
    arxiv: "2309.03409",
    title: "Large Language Models as Optimizers",
    note: "prompt evolution",
  },
  {
    ref: "PromptBreeder",
    arxiv: "2309.16797",
    title: "Promptbreeder: Self-Referential Self-Improvement via Prompt Evolution",
    note: "evolutionary prompts",
  },
  {
    ref: "JudgeFlow",
    arxiv: "2310.04408",
    title: "JudgeFlow: Block-level blame attribution in pipelines",
    note: "block-blame inspiration",
  },
  {
    ref: "Self-Consistency",
    arxiv: "2203.11171",
    title: "Self-Consistency Improves Chain of Thought Reasoning in Language Models",
    note: "majority-vote aggregation in judge panel",
  },
];

export default function Home() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace"]} />
      <div className="real-page home-page">
        <header className="home-hero">
          <HeroTreesBackdrop />
          <div className="home-hero-text">
            <h1>Escalon</h1>
            <p className="lede">
              Architecture-aware meta-optimizer for LLM agents. Drop in any agent, classify its
              archetype, diagnose where it&apos;s failing at the block level, and run 2 to 3 most-likely-to-win
              optimization strategies in parallel. Returns the winner with full lineage.
            </p>
            <Link to="/runs/new" className="btn-primary home-cta">
              &#9654; start new run
            </Link>
          </div>
        </header>

        <section className="home-section">
          <h2>How It Works</h2>
          <ol className="about-list">
            <li>
              <strong>Introspect.</strong> Read the agent (code or trace), classify the archetype
              (solo, multi-agent, tool-heavy, RAG-heavy, hybrid), extract block-level architecture.
            </li>
            <li>
              <strong>Baseline.</strong> Run the agent on an evaluation batch. Score each sample
              with an AdaRubric tailored to the task description.
            </li>
            <li>
              <strong>Diagnose.</strong> Surface failure modes per block. Compute block-blame
              ranking so the meta-selector knows where to apply pressure.
            </li>
            <li>
              <strong>Select.</strong> Veto inappropriate strategies via paper-cited rules
              (e.g. self-consistency vetoed when no verifiable signal). Pick 2 to 3 most-likely-to-win.
            </li>
            <li>
              <strong>Execute.</strong> Run picked strategies in parallel. Each variant is judged
              by a panel of three families (Anthropic, Google, OpenAI) per the JAF protocol.
            </li>
            <li>
              <strong>Compare.</strong> Tournament the variants against the rubric. Surface the
              winner with full lineage and per-judge votes.
            </li>
          </ol>
        </section>

        <section className="home-section">
          <h2>Papers</h2>
          <ul className="paper-list">
            {PAPERS.map((p) => (
              <li key={p.ref} className="paper-row">
                <span className="paper-ref">{p.ref}</span>
                <a
                  className="paper-title"
                  href={`https://arxiv.org/abs/${p.arxiv}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {p.title}
                </a>
                <span className="paper-arxiv">arXiv:{p.arxiv}</span>
                <span className="paper-note">{p.note}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
