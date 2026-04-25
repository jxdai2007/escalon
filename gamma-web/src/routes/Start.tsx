import { useReducer } from "react";

import Step0Picker from "../components/wizard/Step0Picker";
import {
  initialWizardState,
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
      {s.step === 1 && <PlaceholderStep title="step 1 — describe (next task)" />}
      {s.step === 2 && <PlaceholderStep title="step 2 — examples (next task)" />}
      {s.step === 3 && <PlaceholderStep title="step 3 — calibrate (next task)" />}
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
