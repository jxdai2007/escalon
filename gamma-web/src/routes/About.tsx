// About — project description, paper references, terms.
// Route: /about

import AppHeader from "@/components/AppHeader";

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

export default function AboutPage() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "about"]} />
      <div className="real-page">
        <div className="about-page">
          <header className="about-header">
            <h1>About Escalon</h1>
            <p className="about-lede">
              Architecture-aware meta-optimizer for LLM agents. Drop in any agent, classify its
              archetype, diagnose where it's failing at the block level, and run 2 to 3 most-likely-to-win
              optimization strategies in parallel. Returns the winner with full lineage.
            </p>
          </header>

          <section className="about-block">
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

          <section className="about-block">
            <h2>References</h2>
            <p className="about-section-intro">
              Prior work this build is grounded in. Strategy vetoes cite specific results below.
            </p>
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

          <section className="about-block">
            <h2>Terms</h2>
            <p className="about-fineprint">
              Demo build for LA Hacks 2026. No data is stored beyond a local SQLite cache.
              Outbound API calls go to OpenRouter using user-provided keys; nothing leaves
              your machine without those keys. Source available on request.
            </p>
            <p className="about-fineprint">
              Privacy: agent task descriptions, eval inputs, and outputs are sent to the
              configured executor and judge models. Treat any data you provide as
              transmitted to those providers under their respective policies.
            </p>
          </section>
        </div>
      </div>
    </main>
  );
}
