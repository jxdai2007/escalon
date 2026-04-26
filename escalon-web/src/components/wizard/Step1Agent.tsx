import { useEffect, useState } from "react";
import { useOpenRouterModels } from "../../lib/openrouter";

// ---------------------------------------------------------------------------
// Rubric presets
// ---------------------------------------------------------------------------

export const RUBRIC_6DIM = {
  criteria: [
    { name: "Impact",       description: "How materially the output advances the user's goal.", weight: 1.0 },
    { name: "Depth",        description: "Technical depth and rigor; surface vs structural reasoning.", weight: 1.0 },
    { name: "Usability",    description: "How directly actionable the output is for an engineer.", weight: 1.0 },
    { name: "Creativity",   description: "Novelty in approach beyond the obvious solution.", weight: 1.0 },
    { name: "Demo-Ceiling", description: "How compelling this would be in a 3-minute live demo.", weight: 1.0 },
    { name: "Feasibility",  description: "Realistic to implement within session/budget constraints.", weight: 1.0 },
  ],
};

export const RUBRIC_AUTO = {
  criteria: [{ name: "quality", description: "overall output quality vs ideal", weight: 1.0 }],
};

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type RubricMode = "auto" | "6dim";

export interface ModelSelection {
  executor: string;
  judge: string;
  mutator: string;
}

export interface Step1AgentValue {
  rubric: typeof RUBRIC_AUTO | typeof RUBRIC_6DIM;
  models: ModelSelection;
}

interface Props {
  onChange?: (value: Step1AgentValue) => void;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export default function Step1Agent({ onChange }: Props) {
  const [rubricMode, setRubricMode] = useState<RubricMode>("auto");
  const { data: catalog, isLoading: catalogLoading } = useOpenRouterModels();
  const [models, setModels] = useState<ModelSelection>({
    executor: "anthropic/claude-haiku",
    judge:    "anthropic/claude-haiku",
    mutator:  "anthropic/claude-sonnet-4-5",
  });

  // Sync to parent whenever rubricMode or models changes
  useEffect(() => {
    const rubric = rubricMode === "auto" ? RUBRIC_AUTO : RUBRIC_6DIM;
    onChange?.({ rubric, models });
  }, [rubricMode, models, onChange]);

  return (
    <>
      {/* Rubric preset picker */}
      <div className="field">
        <div className="field-label">rubric</div>
        <div className="radio-grid radio-grid--2">
          <div
            className={`radio-card ${rubricMode === "auto" ? "selected" : ""}`}
            onClick={() => setRubricMode("auto")}
          >
            <div className="top">
              <div className="icon">A</div>
              {rubricMode === "auto" && <span style={{ color: "var(--color-accent)", fontSize: 14 }}>✓</span>}
            </div>
            <div className="name">auto-generate</div>
            <div className="desc">derived from task description, cached per agent</div>
          </div>
          <div
            className={`radio-card ${rubricMode === "6dim" ? "selected" : ""}`}
            onClick={() => setRubricMode("6dim")}
          >
            <div className="top">
              <div className="icon">6</div>
              {rubricMode === "6dim" && <span style={{ color: "var(--color-accent)", fontSize: 14 }}>✓</span>}
            </div>
            <div className="name">6-dim preset</div>
            <div className="desc">impact, depth, usability, creativity, demo, feasibility</div>
          </div>
        </div>
      </div>

      {/* Per-role model picker */}
      <div className="field">
        <div className="field-label">models</div>
        <div className="model-grid">
          {(["executor", "judge", "mutator"] as const).map((role) => (
            <div key={role} className="model-row">
              <span className="model-role">{role}</span>
              <select
                className="select-lab"
                value={models[role]}
                disabled={catalogLoading}
                onChange={(e) => setModels((m) => ({ ...m, [role]: e.target.value }))}
              >
                {(catalog ?? []).map((m) => (
                  <option key={m.id} value={m.id}>{m.id}</option>
                ))}
              </select>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
