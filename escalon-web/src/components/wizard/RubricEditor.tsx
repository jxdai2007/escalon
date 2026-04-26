import type { IntakeRubricCriterion } from "../../lib/types";
import { normalizeWeights } from "./wizard-state";

interface Props {
  criteria: IntakeRubricCriterion[];
  onChange: (criteria: IntakeRubricCriterion[]) => void;
}

export default function RubricEditor({ criteria, onChange }: Props) {
  const sum = criteria.reduce((a, c) => a + (c.weight || 0), 0);
  const weightWarn = Math.abs(sum - 1.0) > 0.05;

  function update(i: number, patch: Partial<IntakeRubricCriterion>) {
    const next = criteria.slice();
    next[i] = { ...next[i], ...patch };
    onChange(next);
  }

  function remove(i: number) {
    onChange(criteria.filter((_, j) => j !== i));
  }

  function add() {
    onChange([...criteria, { name: `criterion_${criteria.length + 1}`, description: "", weight: 0.1 }]);
  }

  function normalize() {
    onChange(normalizeWeights(criteria));
  }

  return (
    <div className="rubric-editor">
      <div className="rubric-header">
        <span>criterion</span>
        <span>description</span>
        <span>weight</span>
        <span></span>
      </div>
      {criteria.map((c, i) => (
        <div className="rubric-row" key={i}>
          <input
            className="input-sm"
            value={c.name}
            onChange={(e) => update(i, { name: e.target.value })}
            aria-label={`criterion name ${i}`}
          />
          <input
            className="input-sm"
            value={c.description}
            placeholder="what this criterion measures"
            onChange={(e) => update(i, { description: e.target.value })}
            aria-label={`criterion description ${i}`}
          />
          <input
            className="input-sm input-num"
            type="number"
            step="0.01"
            min="0"
            max="1"
            value={c.weight}
            onChange={(e) => update(i, { weight: Number(e.target.value) || 0 })}
            aria-label={`criterion weight ${i}`}
          />
          <button type="button" className="btn-icon" onClick={() => remove(i)} aria-label="remove">
            ×
          </button>
        </div>
      ))}
      <div className="rubric-footer">
        <button type="button" className="btn-secondary" onClick={add}>
          + add criterion
        </button>
        <p className="wizard-helper" style={{fontSize: 11, color: "var(--color-text-muted)", marginTop: 8}}>
          efficiency criteria (token usage, turn count) are auto-included by default — keeps the agent honest about not over-spending compute when quality is comparable.
        </p>
        <span className={`rubric-sum ${weightWarn ? "warn" : ""}`}>
          weights sum: {sum.toFixed(2)}
          {weightWarn && (
            <button
              type="button"
              className="btn-link"
              onClick={normalize}
              style={{ marginLeft: 8 }}
            >
              normalize to 1.0
            </button>
          )}
        </span>
      </div>
    </div>
  );
}
