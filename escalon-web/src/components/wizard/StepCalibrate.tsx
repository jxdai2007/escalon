import CalibrationTable from "./CalibrationTable";
import type { UnifiedAction, UnifiedWizardState } from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepCalibrate({ state, dispatch }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>calibrate the judge</h2>
        <p>pick a few tasks. score what an ideal answer looks like — gives the judge anchors.</p>
      </div>
      <div className="wizard-card-body">
        <CalibrationTable
          criteria={state.rubric.criteria as any}
          rows={state.calibration as any}
          onChange={(rows: any) => dispatch({ type: "SET_CALIBRATION", calibration: rows })}
        />
      </div>
    </div>
  );
}
