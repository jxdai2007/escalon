import { useState } from "react";

import type { ManualRow } from "../../lib/types";
import { parseInputRows } from "./Step4Confirm.parser";
import type { WizardAdvanced, WizardBudget, WizardSpec } from "./wizard-state";

export { parseInputRows };

interface Props {
  name: string;
  rows: ManualRow[];
  spec: WizardSpec;
  advanced: WizardAdvanced;
  budget: WizardBudget;
  submitting: boolean;
  submitError: string | null;
  canSubmit: boolean;
  onName: (v: string) => void;
  onRows: (rows: ManualRow[]) => void;
  onSpecField: <K extends keyof WizardSpec>(key: K, value: WizardSpec[K]) => void;
  onAdvanced: (patch: Partial<WizardAdvanced>) => void;
  onBudget: (patch: Partial<WizardBudget>) => void;
  onSubmit: () => void;
  onBack: () => void;
}

function rowsToText(rows: ManualRow[]): string {
  return rows.map((r) => r.input).join("\n");
}

export default function Step4Confirm({
  name, rows, spec, advanced, budget,
  submitting, submitError, canSubmit,
  onName, onRows, onSpecField, onAdvanced, onBudget,
  onSubmit, onBack,
}: Props) {
  const [rowsText, setRowsText] = useState(rowsToText(rows));
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const cellsK3 = budget.max_iters * 3;
  const cellsK1 = budget.max_iters;
  const estCostK3 = (cellsK3 * 0.05).toFixed(2);
  const estCostK1 = (cellsK1 * 0.05).toFixed(2);

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">input data + budget + confirm</h1>
      <p className="wizard-sub">
        the prompts the agent generates from. then your budget. then you launch.
      </p>

      <div className="field">
        <label className="field-label" htmlFor="loop-name">loop name</label>
        <input id="loop-name" className="input-sm" value={name}
          placeholder="(auto from task description)"
          onChange={(e) => onName(e.target.value)} style={{ width: "100%" }} />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="input-rows">
          input prompts ({rows.length})
        </label>
        <textarea id="input-rows" className="textarea" rows={8} value={rowsText}
          placeholder={"one per line\n\nprogrammers and coffee\ndating apps\ndeadline anxiety"}
          onChange={(e) => {
            setRowsText(e.target.value);
            onRows(parseInputRows(e.target.value));
          }} />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="block-prompt">
          inferred block prompt (8B — review and tweak)
        </label>
        <textarea id="block-prompt" className="textarea" rows={6}
          value={spec.block_prompt}
          onChange={(e) => onSpecField("block_prompt", e.target.value)} />
        <p className="wizard-helper">
          model: {spec.model} · temperature: {spec.temperature} · max tokens: {spec.max_tokens}
        </p>
      </div>

      <details className="wizard-advanced" open={advancedOpen}
        onToggle={(e) => setAdvancedOpen((e.target as HTMLDetailsElement).open)}>
        <summary>advanced (model, scoring, parallel K, discovery)</summary>
        <div className="wizard-advanced-grid">
          <div className="field">
            <label className="field-label">scoring</label>
            <div className="radio-row">
              {(["hybrid", "council", "rubric"] as const).map((mode) => (
                <label key={mode} className="radio-pill">
                  <input type="radio" name="scoring"
                    checked={advanced.scoring === mode}
                    onChange={() => onAdvanced({ scoring: mode })} />
                  <span>{mode}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="field">
            <label className="field-label">parallel K</label>
            <div className="radio-row">
              <label className="radio-pill">
                <input type="radio" name="k" checked={advanced.parallel_k === 3}
                  onChange={() => onAdvanced({ parallel_k: 3 })} />
                <span>K=3 (default)</span>
              </label>
              <label className="radio-pill">
                <input type="radio" name="k" checked={advanced.parallel_k === 1}
                  onChange={() => onAdvanced({ parallel_k: 1 })} />
                <span>K=1 (cheap)</span>
              </label>
            </div>
          </div>

          <div className="field">
            <label className="field-label">discovery</label>
            <div className="radio-row">
              {(["every_nth", "plateau_only", "off"] as const).map((mode) => (
                <label key={mode} className="radio-pill">
                  <input type="radio" name="discovery"
                    checked={advanced.discovery === mode}
                    onChange={() => onAdvanced({ discovery: mode })} />
                  <span>{mode.replace("_", " ")}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="field">
            <label className="field-label" htmlFor="model-override">model override</label>
            <input id="model-override" className="input-sm" value={spec.model}
              onChange={(e) => onSpecField("model", e.target.value)}
              style={{ width: "100%" }} />
          </div>
        </div>
      </details>

      <div className="wizard-budget-grid">
        <div className="field">
          <label className="field-label" htmlFor="budget-usd">budget cap (USD)</label>
          <input id="budget-usd" className="input-sm input-num" type="number"
            min="1" step="1" value={budget.usd_cap}
            onChange={(e) => onBudget({ usd_cap: Number(e.target.value) || 0 })} />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="budget-iters">max iterations</label>
          <input id="budget-iters" className="input-sm input-num" type="number"
            min="1" step="1" value={budget.max_iters}
            onChange={(e) => onBudget({ max_iters: Number(e.target.value) || 0 })} />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="budget-parallel">parallel</label>
          <input id="budget-parallel" className="input-sm input-num" type="number"
            min="1" step="1" value={budget.parallel}
            onChange={(e) => onBudget({ parallel: Number(e.target.value) || 0 })} />
        </div>
      </div>

      <p className="wizard-helper">
        rough cost estimate: ${advanced.parallel_k === 3 ? estCostK3 : estCostK1} (assuming
        ${advanced.parallel_k === 3 ? cellsK3 : cellsK1} cells × $0.05/cell). actual cost cap:
        ${budget.usd_cap}.
      </p>

      {submitError && (
        <p className="wizard-helper" style={{ color: "#ff5a5a", marginTop: 12 }}>
          submission failed: {submitError}
        </p>
      )}

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" disabled={submitting} onClick={onBack}>
          ← back
        </button>
        <button type="button" className="btn-primary"
          disabled={!canSubmit || submitting} onClick={onSubmit}>
          {submitting ? "starting…" : "start loop ▸"}
        </button>
      </div>
    </div>
  );
}
