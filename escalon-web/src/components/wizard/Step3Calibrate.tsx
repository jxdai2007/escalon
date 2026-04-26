import { useEffect, useRef } from "react";

import { api } from "../../lib/api";
import type { IntakeInferResponse } from "../../lib/types";
import CalibrationTable from "./CalibrationTable";
import RubricEditor from "./RubricEditor";
import type { CalibrationRow, WizardRubric, WizardState } from "./wizard-state";

interface Props {
  state: WizardState;
  onInferStart: () => void;
  onInferSuccess: (payload: IntakeInferResponse) => void;
  onInferFailure: (reason: string) => void;
  onSetRubric: (rubric: WizardRubric) => void;
  onSetCalibration: (rows: CalibrationRow[]) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
  validationReason: string | undefined;
}

export default function Step3Calibrate({
  state,
  onInferStart,
  onInferSuccess,
  onInferFailure,
  onSetRubric,
  onSetCalibration,
  onContinue,
  onBack,
  canContinue,
  validationReason,
}: Props) {
  const fired = useRef(false);

  useEffect(() => {
    if (fired.current) return;
    if (state.spec) return; // already inferred (e.g. user came back)
    fired.current = true;
    onInferStart();
    api.intake
      .infer({
        description: state.description,
        values_text: state.values_text,
        good_examples: state.good_examples,
        bad_examples: state.bad_examples,
      })
      .then((payload) => onInferSuccess(payload))
      .catch((err: Error) => onInferFailure(err.message ?? "infer failed"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function rederive() {
    fired.current = false;
    onInferStart();
    api.intake
      .infer({
        description: state.description,
        values_text: state.values_text,
        good_examples: state.good_examples,
        bad_examples: state.bad_examples,
      })
      .then((payload) => onInferSuccess(payload))
      .catch((err: Error) => onInferFailure(err.message ?? "infer failed"));
  }

  if (state.inferring && !state.rubric) {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">calibrate the rubric</h1>
        <p className="wizard-sub">generating rubric…</p>
        <div className="spinner" aria-busy="true" />
      </div>
    );
  }

  if (state.inferError && !state.rubric) {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">calibrate the rubric</h1>
        <p className="wizard-sub" style={{ color: "#ff5a5a" }}>
          inference failed: {state.inferError}
        </p>
        <button type="button" className="btn-primary" onClick={rederive}>
          try again
        </button>
        <div className="wizard-footer">
          <button type="button" className="btn-secondary" onClick={onBack}>
            ← back
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">calibrate the rubric</h1>
      <p className="wizard-sub">
        edit criteria + score the seeded examples 1–5 per criterion. ≥3 calibration rows + ≥3
        criteria + weights sum to ~1.0 to continue.
      </p>

      {state.rubric && <RubricEditor criteria={state.rubric.criteria} onChange={(c) => onSetRubric({ criteria: c })} />}

      <h2 className="wizard-h2" style={{ marginTop: 24 }}>
        calibration set ({state.calibration.length} rows)
      </h2>
      {state.rubric && (
        <CalibrationTable
          criteria={state.rubric.criteria}
          rows={state.calibration}
          onChange={onSetCalibration}
        />
      )}

      <div style={{ display: "flex", gap: 12, marginTop: 16 }}>
        <button
          type="button"
          className="btn-secondary"
          disabled={state.inferring}
          onClick={rederive}
          title="regenerate rubric proposal from current description + values + examples (note: does not consume calibration scores yet — V-C score integration is a follow-up task)"
        >
          {state.inferring ? "re-deriving…" : "re-derive rubric"}
        </button>
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>
          ← back
        </button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
          title={canContinue ? undefined : validationReason}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
