// Strategies — read-only catalog backed by escalon-data.

import AppHeader from "@/components/AppHeader";
import { STRATEGY_CATALOG, FORBIDDEN_RULES } from "@/lib/escalon-data";

export default function StrategiesPage() {
  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "strategies"]} />
      <div className="real-page">
        <h1>strategy library</h1>
        <p className="lede">
          5 optimization strategies in v0. Each card lists when it helps, cost class, and
          hardcoded contraindications (with paper citations) — vetoed by the meta-selector
          before the LLM ever sees them.
        </p>
        <div className="strat-grid">
          {Object.entries(STRATEGY_CATALOG).map(([name, s]) => {
            const forbidden = FORBIDDEN_RULES[name] || {};
            return (
              <div key={name} className="strat-card">
                <div className="head">
                  <span className="glyph">{s.glyph}</span>
                  <span className="name">{name}</span>
                  <span className={`safety ${s.safety}`}>
                    {s.safety === "always" ? "always safe" : "conditional"}
                  </span>
                </div>
                <div className="desc">{s.description}</div>
                <div className="meta">
                  <div><div className="k">when it helps</div><div className="v">{s.when_it_helps}</div></div>
                  <div><div className="k">granularity</div><div className="v">{s.granularity}</div></div>
                  <div><div className="k">cost</div><div className="v">{s.cost}</div></div>
                </div>
                {Object.keys(forbidden).length > 0 && (
                  <div className="forbidden">
                    <div className="head2">forbidden when</div>
                    {Object.entries(forbidden).map(([tag, reason]) => (
                      <div key={tag} className="tag-row">
                        <span className="tag">{tag}</span> · {reason.slice(0, 110)}…
                      </div>
                    ))}
                  </div>
                )}
                {s.paper !== "—" && <div className="paper">{s.paper}</div>}
              </div>
            );
          })}
        </div>
      </div>
    </main>
  );
}
