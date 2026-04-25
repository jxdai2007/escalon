import { useReducer } from "react";
import { useNavigate } from "react-router-dom";

import Step0Picker from "../components/wizard/Step0Picker";
import Step1Describe from "../components/wizard/Step1Describe";
import Step2Examples from "../components/wizard/Step2Examples";
import Step3Calibrate from "../components/wizard/Step3Calibrate";
import Step4Confirm from "../components/wizard/Step4Confirm";
import {
  buildLoopConfigFromWizard,
  initialWizardState,
  validateStep1,
  validateStep3,
  validateStep4,
  wizardReducer,
} from "../components/wizard/wizard-state";
import { api } from "../lib/api";

export default function Start() {
  const [s, dispatch] = useReducer(wizardReducer, undefined, initialWizardState);
  const navigate = useNavigate();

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
      {s.step === 4 && s.spec && s.rubric && (() => {
        const v = validateStep4(s);
        return (
          <Step4Confirm
            name={s.name}
            rows={s.input_rows}
            spec={s.spec}
            advanced={s.advanced}
            budget={s.budget}
            submitting={s.submitting}
            submitError={s.submitError}
            canSubmit={v.ok}
            onName={(value) => dispatch({ type: "SET_NAME", value })}
            onRows={(rows) => dispatch({ type: "SET_INPUT_ROWS", rows })}
            onSpecField={(key, value) => dispatch({ type: "SET_SPEC_FIELD", key, value } as never)}
            onAdvanced={(advanced) => dispatch({ type: "SET_ADVANCED", advanced })}
            onBudget={(budget) => dispatch({ type: "SET_BUDGET", budget })}
            onBack={() => dispatch({ type: "GOTO_STEP", step: 3 })}
            onSubmit={async () => {
              dispatch({ type: "SUBMIT_START" });
              try {
                const cfg = buildLoopConfigFromWizard(s);
                const { loop_id } = await api.createLoop(cfg);
                await api.startLoop(loop_id);
                navigate(`/loops/${loop_id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                dispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}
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
