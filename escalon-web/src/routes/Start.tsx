import { useReducer } from "react";
import { useNavigate } from "react-router-dom";

import Step0Picker from "../components/wizard/Step0Picker";
import Step1Describe from "../components/wizard/Step1Describe";
import Step2Examples from "../components/wizard/Step2Examples";
import Step3Calibrate from "../components/wizard/Step3Calibrate";
import Step4Confirm from "../components/wizard/Step4Confirm";
import Step1IntentCompare from "../components/wizard/Step1IntentCompare";
import Step2IntentTasks from "../components/wizard/Step2IntentTasks";
import Step1TaskList from "../components/wizard/Step1TaskList";
import StepCompareModelsConfirm from "../components/wizard/StepCompareModelsConfirm";
import {
  buildLoopConfigFromWizard,
  initialWizardState,
  validateStep1,
  validateStep3,
  validateStep4,
  wizardReducer,
} from "../components/wizard/wizard-state";
import {
  buildBakeoffRequestForTaskList,
  compareReducer,
  initialCompareState,
  validateIntentStep1,
  validateIntentStep2,
  validateModelsStep,
  validateTaskListStep1,
} from "../components/wizard/wizard-state-compare";
import type { CompareGoalCell } from "../components/wizard/wizard-state-compare";
import { api } from "../lib/api";
import { createBakeoff, runBakeoff } from "../lib/bakeoff";

type Cell = "none" | "optimize" | "intent_compare" | "codebase_compare" | "task_list_compare";

function classifyCell(input: string, goal: string): CompareGoalCell | "optimize" | "none" {
  if (input === "intent" && goal === "optimize") return "optimize";
  if (input === "intent" && goal === "compare") return "intent_compare";
  if (input === "codebase" && goal === "compare") return "codebase_compare";
  if (input === "task_list" && goal === "compare") return "task_list_compare";
  return "none";
}

export default function Start() {
  const [optS, optDispatch] = useReducer(wizardReducer, undefined, initialWizardState);
  const [cmpS, cmpDispatch] = useReducer(compareReducer, undefined, initialCompareState);
  const navigate = useNavigate();

  const cell: Cell = optS.step === 0
    ? "none"
    : (classifyCell(optS.input, optS.goal) as Cell);

  return (
    <main className="wizard-shell">
      <header className="wizard-progress">
        <span className={`wizard-dot ${optS.step >= 0 ? "active" : ""}`}>start</span>
        {cell === "optimize" && (
          <>
            <span className={`wizard-dot ${optS.step >= 1 ? "active" : ""}`}>describe</span>
            <span className={`wizard-dot ${optS.step >= 2 ? "active" : ""}`}>examples</span>
            <span className={`wizard-dot ${optS.step >= 3 ? "active" : ""}`}>calibrate</span>
            <span className={`wizard-dot ${optS.step >= 4 ? "active" : ""}`}>confirm</span>
          </>
        )}
        {cell === "task_list_compare" && (
          <>
            <span className={`wizard-dot ${cmpS.step >= 1 ? "active" : ""}`}>tasks</span>
            <span className={`wizard-dot ${cmpS.step >= 2 ? "active" : ""}`}>models</span>
          </>
        )}
        {cell === "intent_compare" && (
          <>
            <span className={`wizard-dot ${cmpS.step >= 1 ? "active" : ""}`}>describe</span>
            <span className={`wizard-dot ${cmpS.step >= 2 ? "active" : ""}`}>review tasks</span>
            <span className={`wizard-dot ${cmpS.step >= 3 ? "active" : ""}`}>models</span>
          </>
        )}
      </header>

      {/* Step 0 — picker */}
      {optS.step === 0 && (
        <Step0Picker
          selected={{ input: optS.input, goal: optS.goal }}
          onPick={(input, goal) => {
            optDispatch({ type: "SET_INPUT_GOAL", input, goal });
            // T1.3 (codebase, compare): redirect to existing codebase wizard.
            if (input === "codebase" && goal === "compare") {
              navigate("/bakeoff/new");
            }
          }}
          onContinue={() => optDispatch({ type: "GOTO_STEP", step: 1 })}
        />
      )}

      {/* (intent, optimize) — existing 4-step flow from P10 */}
      {cell === "optimize" && optS.step === 1 && (
        <Step1Describe
          description={optS.description}
          valuesText={optS.values_text}
          onDescription={(v) => optDispatch({ type: "SET_DESCRIPTION", value: v })}
          onValues={(v) => optDispatch({ type: "SET_VALUES_TEXT", value: v })}
          onContinue={() => optDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateStep1(optS).ok}
        />
      )}
      {cell === "optimize" && optS.step === 2 && (
        <Step2Examples
          initialGood={optS.good_examples}
          initialBad={optS.bad_examples}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 1 })}
          onContinue={(good, bad) => {
            optDispatch({ type: "SET_GOOD_EXAMPLES", value: good });
            optDispatch({ type: "SET_BAD_EXAMPLES", value: bad });
            optDispatch({ type: "GOTO_STEP", step: 3 });
          }}
        />
      )}
      {cell === "optimize" && optS.step === 3 && (() => {
        const v = validateStep3(optS);
        return (
          <Step3Calibrate
            state={optS}
            onInferStart={() => optDispatch({ type: "INFER_START" })}
            onInferSuccess={(payload) => optDispatch({ type: "INFER_SUCCESS", payload })}
            onInferFailure={(reason) => optDispatch({ type: "INFER_FAILURE", reason })}
            onSetRubric={(rubric) => optDispatch({ type: "SET_RUBRIC", rubric })}
            onSetCalibration={(rows) => optDispatch({ type: "SET_CALIBRATION", rows })}
            onBack={() => optDispatch({ type: "GOTO_STEP", step: 2 })}
            onContinue={() => optDispatch({ type: "GOTO_STEP", step: 4 })}
            canContinue={v.ok}
            validationReason={v.reason}
          />
        );
      })()}
      {cell === "optimize" && optS.step === 4 && optS.spec && optS.rubric && (() => {
        const v = validateStep4(optS);
        return (
          <Step4Confirm
            name={optS.name}
            rows={optS.input_rows}
            spec={optS.spec}
            advanced={optS.advanced}
            budget={optS.budget}
            submitting={optS.submitting}
            submitError={optS.submitError}
            canSubmit={v.ok}
            onName={(value) => optDispatch({ type: "SET_NAME", value })}
            onRows={(rows) => optDispatch({ type: "SET_INPUT_ROWS", rows })}
            onSpecField={(key, value) => optDispatch({ type: "SET_SPEC_FIELD", key, value } as never)}
            onAdvanced={(advanced) => optDispatch({ type: "SET_ADVANCED", advanced })}
            onBudget={(budget) => optDispatch({ type: "SET_BUDGET", budget })}
            onBack={() => optDispatch({ type: "GOTO_STEP", step: 3 })}
            onSubmit={async () => {
              optDispatch({ type: "SUBMIT_START" });
              try {
                const cfg = buildLoopConfigFromWizard(optS);
                const { loop_id } = await api.createLoop(cfg);
                await api.startLoop(loop_id);
                navigate(`/loops/${loop_id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                optDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}

      {/* (task_list, compare) — T1.4 */}
      {cell === "task_list_compare" && cmpS.step === 1 && (
        <Step1TaskList
          tasks={cmpS.tasks}
          onTasks={(tasks) => cmpDispatch({ type: "SET_TASKS", tasks })}
          onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateTaskListStep1(cmpS).ok}
        />
      )}
      {cell === "task_list_compare" && cmpS.step === 2 && (() => {
        const v = validateModelsStep(cmpS);
        return (
          <StepCompareModelsConfirm
            models={cmpS.models}
            evaluator={cmpS.evaluator}
            taskCount={cmpS.tasks.length}
            submitting={cmpS.submitting}
            submitError={cmpS.submitError}
            canSubmit={v.ok}
            onModels={(models) => cmpDispatch({ type: "SET_MODELS", models })}
            onEvaluator={(evaluator) => cmpDispatch({ type: "SET_EVALUATOR", evaluator })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 1 })}
            onSubmit={async () => {
              cmpDispatch({ type: "SUBMIT_START" });
              try {
                const req = buildBakeoffRequestForTaskList(cmpS);
                const { id } = await createBakeoff(req);
                await runBakeoff(id);
                navigate(`/bakeoff/${id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                cmpDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}

      {/* (intent, compare) — T1.2 */}
      {cell === "intent_compare" && cmpS.step === 1 && (
        <Step1IntentCompare
          description={cmpS.description}
          valuesText={cmpS.values_text}
          onDescription={(v) => cmpDispatch({ type: "SET_DESCRIPTION", value: v })}
          onValues={(v) => cmpDispatch({ type: "SET_VALUES", value: v })}
          onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
          onBack={() => optDispatch({ type: "GOTO_STEP", step: 0 })}
          canContinue={validateIntentStep1(cmpS).ok}
        />
      )}
      {cell === "intent_compare" && cmpS.step === 2 && (() => {
        const v = validateIntentStep2(cmpS);
        return (
          <Step2IntentTasks
            description={cmpS.description}
            valuesText={cmpS.values_text}
            tasks={cmpS.tasks}
            onTasks={(tasks) => cmpDispatch({ type: "SET_TASKS", tasks })}
            onToggleAccepted={(id) => cmpDispatch({ type: "TOGGLE_TASK_ACCEPTED", id })}
            onContinue={() => cmpDispatch({ type: "GOTO_STEP", step: 3 })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 1 })}
            canContinue={v.ok}
            validationReason={v.reason}
          />
        );
      })()}
      {cell === "intent_compare" && cmpS.step === 3 && (() => {
        const v = validateModelsStep(cmpS);
        return (
          <StepCompareModelsConfirm
            models={cmpS.models}
            evaluator={cmpS.evaluator}
            taskCount={cmpS.tasks.filter((t) => t.accepted).length}
            submitting={cmpS.submitting}
            submitError={cmpS.submitError}
            canSubmit={v.ok}
            onModels={(models) => cmpDispatch({ type: "SET_MODELS", models })}
            onEvaluator={(evaluator) => cmpDispatch({ type: "SET_EVALUATOR", evaluator })}
            onBack={() => cmpDispatch({ type: "GOTO_STEP", step: 2 })}
            onSubmit={async () => {
              cmpDispatch({ type: "SUBMIT_START" });
              try {
                const req = buildBakeoffRequestForTaskList(cmpS);
                const { id } = await createBakeoff(req);
                await runBakeoff(id);
                navigate(`/bakeoff/${id}`);
              } catch (err) {
                const msg = err instanceof Error ? err.message : String(err);
                cmpDispatch({ type: "SUBMIT_FAILURE", reason: msg });
              }
            }}
          />
        );
      })()}
    </main>
  );
}
