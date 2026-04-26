import ModelPicker from "./ModelPicker";
import type { CompareEvaluator } from "./wizard-state-compare";

interface Props {
  models: string[];
  evaluator: CompareEvaluator;
  taskCount: number;
  submitting: boolean;
  submitError: string | null;
  canSubmit: boolean;
  onModels: (models: string[]) => void;
  onEvaluator: (evaluator: CompareEvaluator) => void;
  onSubmit: () => void;
  onBack: () => void;
}

export default function StepCompareModelsConfirm({
  models, evaluator, taskCount,
  submitting, submitError, canSubmit,
  onModels, onEvaluator, onSubmit, onBack,
}: Props) {
  const cells = taskCount * models.length;
  const perCell = evaluator === "council" ? 0.05 : 0.005;
  const estCost = (cells * perCell).toFixed(2);

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">pick models</h1>
      <p className="wizard-sub">
        each model runs every task. winner = highest mean score per task.
      </p>

      <ModelPicker selected={models} onChange={onModels} />

      <div className="field">
        <label className="field-label">evaluator</label>
        <div className="radio-row">
          {(["rubric", "council"] as const).map((mode) => (
            <label key={mode} className="radio-pill">
              <input
                type="radio"
                name="evaluator"
                checked={evaluator === mode}
                onChange={() => onEvaluator(mode)}
              />
              <span>
                {mode}
                {mode === "rubric" ? " (cheap)" : " (lower variance)"}
              </span>
            </label>
          ))}
        </div>
      </div>

      <p className="wizard-helper">
        {taskCount} task{taskCount === 1 ? "" : "s"} × {models.length} model
        {models.length === 1 ? "" : "s"} = {cells} cells. estimated cost: ${estCost}.
      </p>

      {submitError && (
        <p className="wizard-helper" style={{ color: "#ff5a5a", marginTop: 12 }}>
          submit failed: {submitError}
        </p>
      )}

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" disabled={submitting} onClick={onBack}>
          ← back
        </button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canSubmit || submitting}
          onClick={onSubmit}
        >
          {submitting ? "starting…" : "start bake-off ▸"}
        </button>
      </div>
    </div>
  );
}
