// Agents — registered reference agents from the escalon codebase.

import { useNavigate } from "react-router-dom";
import AppHeader from "@/components/AppHeader";
import { REFERENCE_AGENTS } from "@/lib/escalon-data";

export default function AgentsPage() {
  const navigate = useNavigate();
  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "agents"]} />
      <div className="real-page">
        <h1>registered agents</h1>
        <p className="lede">3 reference agents from the Escalon codebase. Click any to launch a sim.</p>
        <div className="strat-grid">
          {Object.values(REFERENCE_AGENTS).map((a) => (
            <div
              key={a.id}
              className="strat-card"
              style={{ cursor: "pointer" }}
              onClick={() => navigate(`/sim/${a.id}`)}
            >
              <div className="head">
                <span className="glyph">
                  {a.archetype === "solo" ? "○" : a.archetype === "multi-agent" ? "⊞" : "⌬"}
                </span>
                <span className="name">{a.name}</span>
                <span className="safety always">{a.archetype}</span>
              </div>
              <div className="desc">{a.task_description}</div>
              <div className="meta">
                <div><div className="k">blocks</div><div className="v">{a.blocks.join(" → ")}</div></div>
                <div><div className="k">tools</div><div className="v">{a.arch_profile.num_tools}</div></div>
                <div><div className="k">dataset</div><div className="v">{a.dataset}</div></div>
                <div><div className="k">baseline</div><div className="v">{a.baseline_score.toFixed(3)}</div></div>
              </div>
              <div className="paper">▸ run sim</div>
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
