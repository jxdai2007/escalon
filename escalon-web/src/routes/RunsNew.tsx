import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import AppHeader from "@/components/AppHeader";
import { InferLoadingRail } from "@/components/wizard/InferLoadingRail";
import { StepInput } from "@/components/wizard/StepInput";
import { StepRubric } from "@/components/wizard/StepRubric";
import { StepCalibrate } from "@/components/wizard/StepCalibrate";
import { StepConfirm } from "@/components/wizard/StepConfirm";
import { inferRubric } from "@/lib/intake-infer";
import {
  initialUnifiedWizardState,
  unifiedWizardReducer,
  validateUnifiedStep,
  type UnifiedStep,
} from "@/components/wizard/wizard-state";
import {
  buildInferRequestFromState,
  shouldShowInferRail,
  startInferRun,
  type InferStage,
} from "./RunsNew.infer";

const STEPS: { n: UnifiedStep; label: string }[] = [
  { n: 1, label: "input" },
  { n: 2, label: "rubric" },
  { n: 3, label: "calibrate" },
  { n: 4, label: "models · confirm" },
];

export default function RunsNew() {
  const [state, dispatch] = useReducer(unifiedWizardReducer, undefined, () => initialUnifiedWizardState());
  const [inferStage, setInferStage] = useState<InferStage>("parse");
  const inferRunRef = useRef(0);

  const v = validateUnifiedStep(state, state.step);
  const canAdvance = v.ok;
  const showInferRail = shouldShowInferRail(state);
  const canGoBack = state.step > 1 && !(state.step === 2 && state.inferring);

  const inferRequest = useMemo(() => buildInferRequestFromState(state), [state]);

  useEffect(() => {
    if (state.step !== 2 || !state.inferring || !inferRequest) return;
    return startInferRun({
      request: inferRequest,
      runRef: inferRunRef,
      infer: inferRubric,
      setStage: setInferStage,
      onSuccess: (payload) => dispatch({ type: "INFER_SUCCESS", payload }),
      onFailure: (error) => dispatch({ type: "INFER_FAILURE", error }),
    });
  }, [dispatch, inferRequest, state.inferring, state.step]);

  useEffect(() => {
    if (!state.inferring && !state.inferError) {
      setInferStage("parse");
    } else if (state.inferError) {
      setInferStage("error");
    }
  }, [state.inferError, state.inferring]);

  const handleAdvance = () => {
    if (state.step === 1) {
      if (state.goal === "compare") {
        dispatch({ type: "GOTO_STEP", step: 4 });
        return;
      }
      dispatch({ type: "GOTO_STEP", step: 2 });
      dispatch({ type: "INFER_START" });
      return;
    }
    dispatch({ type: "GOTO_STEP", step: (state.step + 1) as UnifiedStep });
  };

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
          {state.step === 2 &&
            (showInferRail ? (
              <InferLoadingRail
                stage={inferStage}
                error={state.inferError}
                onRetry={() => {
                  setInferStage("parse");
                  dispatch({ type: "RETRY_INFER" });
                }}
                onContinue={() => dispatch({ type: "USE_DEFAULT_RUBRIC" })}
              />
            ) : (
              <StepRubric state={state} dispatch={dispatch} />
            ))}
          {state.step === 3 && <StepCalibrate state={state} dispatch={dispatch} />}
          {state.step === 4 && <StepConfirm state={state} dispatch={dispatch} />}

          {state.step < 4 && (
            <div className="wizard-card-foot">
              <div className="left">
                {canGoBack && (
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={() => dispatch({
                      type: "GOTO_STEP",
                      step: (state.goal === "compare" && state.step === 4 ? 1 : state.step - 1) as UnifiedStep,
                    })}
                  >
                    ← back
                  </button>
                )}
              </div>
              <div className="right">
                {!canAdvance && v.reason && <p className="wizard-foot-hint error">{v.reason}</p>}
                {v.ok && v.warning && <p className="wizard-foot-hint">{v.warning}</p>}
                <button
                  type="button"
                  className="btn-primary"
                  disabled={!canAdvance}
                  onClick={handleAdvance}
                >
                  next →
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
