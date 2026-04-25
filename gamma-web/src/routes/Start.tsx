import { useReducer } from "react";

import Step0Picker from "../components/wizard/Step0Picker";
import Step1Describe from "../components/wizard/Step1Describe";
import Step2Examples from "../components/wizard/Step2Examples";
import Step3Calibrate from "../components/wizard/Step3Calibrate";
import {
  initialWizardState,
  validateStep1,
  validateStep3,
  wizardReducer,
} from "../components/wizard/wizard-state";

export default function Start() {
  const [s, dispatch] = useReducer(wizardReducer, undefined, initialWizardState);

  return (
    <main className="wizard-shell">
      <header className="wizard-progress">
        <span className={`wizard-dot ${s.step >= 0 ? "active" : ""}`}>start</span>
        <span className={`wizard-dot ${s.step >= 1 ? "active" : ""}`}>describe</span>
        <span className={`wizard-dot ${s.step >= 2 ? "active" : ""}`}>examples</span>
        <span className={`wizard-dot ${s.step >= 3 ? "active" : ""}`}>calibrate</span>
        <span className={`wizard-dot ${s.step >= 4 ? "active" : ""}`}>confirm</span>
      </header>

      {s.step === 0 && (
        <Step0Picker
          selected={{ input: s.input, goal: s.goal }}
          onPick={(input, goal) => dispatch({ type: "SET_INPUT_GOAL", input, goal })}
          onContinue={() => dispatch({ type: "GOTO_STEP", step: 1 })}
        />
      )}
      {s.step === 1 && (
        <Step1Describe
          description={s.description}
          valuesText={s.values_text}
          onDescription={(v) => dispatch({ type: "SET_DESCRIPTION", value: v })}
          onValues={(v) => dispatch({ type: "SET_VALUES_TEXT", value: v })}
          onContinue={() => dispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => dispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateStep1(s).ok}
        />
      )}
      {s.step === 2 && (
        <Step2Examples
          initialGood={s.good_examples}
          initialBad={s.bad_examples}
          onBack={() => dispatch({ type: "GOTO_STEP", step: 1 })}
          onContinue={(good, bad) => {
            dispatch({ type: "SET_GOOD_EXAMPLES", value: good });
            dispatch({ type: "SET_BAD_EXAMPLES", value: bad });
            dispatch({ type: "GOTO_STEP", step: 3 });
          }}
        />
      )}
      {s.step === 3 && (() => {
        const v = validateStep3(s);
        return (
          <Step3Calibrate
            state={s}
            onInferStart={() => dispatch({ type: "INFER_START" })}
            onInferSuccess={(payload) => dispatch({ type: "INFER_SUCCESS", payload })}
            onInferFailure={(reason) => dispatch({ type: "INFER_FAILURE", reason })}
            onSetRubric={(rubric) => dispatch({ type: "SET_RUBRIC", rubric })}
            onSetCalibration={(rows) => dispatch({ type: "SET_CALIBRATION", rows })}
            onBack={() => dispatch({ type: "GOTO_STEP", step: 2 })}
            onContinue={() => dispatch({ type: "GOTO_STEP", step: 4 })}
            canContinue={v.ok}
            validationReason={v.reason}
          />
        );
      })()}
      {s.step === 4 && <PlaceholderStep title="step 4 — confirm (next task)" />}
    </main>
  );
}

function PlaceholderStep({ title }: { title: string }) {
  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">{title}</h1>
      <p className="wizard-sub">implementation arrives in a later P10 task.</p>
    </div>
  );
}
