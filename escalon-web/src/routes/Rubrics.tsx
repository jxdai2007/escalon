// Rubrics — AdaRubric criteria per agent.

import AppHeader from "@/components/AppHeader";
import { RUBRICS, REFERENCE_AGENTS } from "@/lib/escalon-data";

export default function RubricsPage() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "rubrics"]} />
      <div className="real-page">
        <h1>rubrics</h1>
        <p className="lede">
          AdaRubric-compatible criteria per agent. Stage 1 generates from task description (cached);
          Stage 2 grades K×N (steps × criteria) with confidence + recency decay; Stage 3
          DimensionAwareFilter prevents masking.
        </p>
        {Object.entries(RUBRICS).map(([key, r]) => {
          const agent = REFERENCE_AGENTS[key];
          return (
            <div key={key} className="rubric-card">
              <div className="head">
                <span className="name">{r.name}</span>
                {agent && (
                  <span className="archetype">
                    {agent.archetype} · {agent.name}
                  </span>
                )}
              </div>
              {r.criteria.map((c) => (
                <div key={c.name} className="crit-row">
                  <span className="name">{c.name}</span>
                  <span className="weight">w={c.weight.toFixed(1)}</span>
                  <span className="desc">{c.description}</span>
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </main>
  );
}
