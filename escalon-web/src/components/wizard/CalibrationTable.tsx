import type * as React from "react";

import type { IntakeRubricCriterion } from "../../lib/types";
import type { CalibrationRow } from "./wizard-state";

interface Props {
  criteria: IntakeRubricCriterion[];
  rows: CalibrationRow[];
  onChange: (rows: CalibrationRow[]) => void;
}

export default function CalibrationTable({ criteria, rows, onChange }: Props) {
  function update(i: number, patch: Partial<CalibrationRow>) {
    const next = rows.slice();
    next[i] = { ...next[i], ...patch };
    onChange(next);
  }

  function remove(i: number) {
    onChange(rows.filter((_, j) => j !== i));
  }

  function add() {
    const blank: CalibrationRow = {
      input: "",
      output: "",
      scores: Object.fromEntries(criteria.map((c) => [c.name, 3])),
      tier: "intermediate",
    };
    onChange([...rows, blank]);
  }

  return (
    <div
      className="cal-table"
      style={{ ["--n-criteria" as unknown as keyof React.CSSProperties]: criteria.length }}
    >
      <div className="cal-header">
        <span>tier</span>
        <span>input</span>
        <span>output</span>
        {criteria.map((c) => (
          <span key={c.name} className="cal-criterion-head">
            {c.name}
          </span>
        ))}
        <span></span>
      </div>
      {rows.map((row, i) => (
        <div className="cal-row" key={i}>
          <span className={`cal-tier-pill cal-tier-${row.tier ?? "intermediate"}`}>
            {row.tier === "liked" ? "γ⁵" : row.tier === "disliked" ? "γ¹" : "mid"}
          </span>
          <textarea
            className="textarea-xs"
            rows={2}
            value={row.input}
            placeholder="input prompt"
            onChange={(e) => update(i, { input: e.target.value })}
          />
          <textarea
            className="textarea-xs"
            rows={2}
            value={row.output}
            placeholder="output to score"
            onChange={(e) => update(i, { output: e.target.value })}
          />
          {criteria.map((c) => (
            <input
              key={c.name}
              className="input-sm input-num"
              type="number"
              min="1"
              max="5"
              value={row.scores[c.name] ?? 3}
              onChange={(e) =>
                update(i, {
                  scores: { ...row.scores, [c.name]: Number(e.target.value) || 0 },
                })
              }
              aria-label={`${c.name} score for row ${i}`}
            />
          ))}
          <button type="button" className="btn-icon" onClick={() => remove(i)} aria-label="remove">
            ×
          </button>
        </div>
      ))}
      <div className="cal-footer">
        <button type="button" className="btn-secondary" onClick={add}>
          + add calibration row
        </button>
      </div>
    </div>
  );
}
