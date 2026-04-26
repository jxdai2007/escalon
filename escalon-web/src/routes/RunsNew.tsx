import { useReducer } from "react";
import AppHeader from "@/components/AppHeader";
import { StepInput } from "@/components/wizard/StepInput";
import { StepRubric } from "@/components/wizard/StepRubric";
import { StepCalibrate } from "@/components/wizard/StepCalibrate";
import { StepConfirm } from "@/components/wizard/StepConfirm";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  validateUnifiedStep,
  type UnifiedStep,
} from "@/components/wizard/wizard-state";

const STEPS: { n: UnifiedStep; label: string }[] = [
  { n: 1, label: "input" },
  { n: 2, label: "rubric" },
  { n: 3, label: "calibrate" },
  { n: 4, label: "models · confirm" },
];

export default function RunsNew() {
  const [state, dispatch] = useReducer(unifiedWizardReducer, undefined, () => initialUnifiedWizardState());

  const v = validateUnifiedStep(state, state.step);
  const canAdvance = v.ok;

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", "new"]} />
      <div className="wizard-shell">
        <div className="wizard">
          <div className="wizard-progress">
            {STEPS.map((s) => (
              <div
                key={s.n}
                className={`step ${state.step > s.n ? "done" : state.step === s.n ? "active" : ""}`}
                onClick={() => state.step > s.n && dispatch({ type: "GOTO_STEP", step: s.n })}
                style={{ cursor: state.step > s.n ? "pointer" : "default" }}
              >
                <div className="num">{state.step > s.n ? "✓" : s.n}</div>
                <span className="label">{s.label}</span>
              </div>
            ))}
          </div>

          {state.step === 1 && <StepInput state={state} dispatch={dispatch} />}
          {state.step === 2 && <StepRubric state={state} dispatch={dispatch} />}
          {state.step === 3 && <StepCalibrate state={state} dispatch={dispatch} />}
          {state.step === 4 && <StepConfirm state={state} dispatch={dispatch} />}

          {state.step < 4 && (
            <div className="wizard-nav">
              {state.step > 1 && (
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => dispatch({ type: "GOTO_STEP", step: (state.step - 1) as UnifiedStep })}
                >
                  ← back
                </button>
              )}
              <button
                type="button"
                className="btn-primary"
                disabled={!canAdvance}
                onClick={() => dispatch({ type: "GOTO_STEP", step: (state.step + 1) as UnifiedStep })}
              >
                next →
              </button>
              {!canAdvance && v.reason && <p className="error">{v.reason}</p>}
              {v.ok && v.warning && <p className="muted">{v.warning}</p>}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
