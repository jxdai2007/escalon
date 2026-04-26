import type {
  UnifiedWizardState,
} from "@/components/wizard/wizard-state";
import type {
  InferRubricRequest,
  InferRubricResponse,
} from "@/lib/types";

export type InferStage = "parse" | "synthesise" | "score" | "done" | "error";

export function shouldShowInferRail(state: UnifiedWizardState) {
  return state.step === 2 && (state.inferring || !!state.inferError);
}

export function buildInferRequestFromState(
  state: UnifiedWizardState,
): InferRubricRequest | null {
  if (state.source === "task_list") {
    return {
      source: "task_list",
      description: state.description || undefined,
      tasks: state.tasks.filter((task) => task.accepted).map((task) => ({
        input: task.input,
        ideal_output: task.ideal_output,
      })),
    };
  }
  if (state.source === "intent") {
    return {
      source: "describe",
      description: state.description,
      values_text: state.values_text || undefined,
    };
  }
  if (state.source === "codebase") {
    return {
      source: "codebase",
      repo_url: state.repo_url || undefined,
      repo_path: state.repo_path || undefined,
    };
  }
  if (state.source === "agent") {
    let description = "";
    try {
      description = JSON.parse(state.agent_spec_json || "").task_description || "";
    } catch {
      description = "";
    }
    return {
      source: "describe",
      description,
    };
  }
  return null;
}

interface StartInferRunArgs {
  request: InferRubricRequest;
  runRef: { current: number };
  infer: (request: InferRubricRequest) => Promise<InferRubricResponse>;
  setStage: (stage: InferStage) => void;
  onSuccess: (payload: InferRubricResponse) => void;
  onFailure: (message: string) => void;
  schedule?: (fn: () => void, ms: number) => number;
  clearSchedule?: (id: number) => void;
}

export function startInferRun({
  request,
  runRef,
  infer,
  setStage,
  onSuccess,
  onFailure,
  schedule = window.setTimeout,
  clearSchedule = window.clearTimeout,
}: StartInferRunArgs) {
  const runId = runRef.current + 1;
  runRef.current = runId;
  let cancelled = false;
  let successTimer: number | null = null;

  setStage("parse");
  const stageTimers = [
    schedule(() => {
      if (!cancelled && runRef.current === runId) setStage("synthesise");
    }, 650),
    schedule(() => {
      if (!cancelled && runRef.current === runId) setStage("score");
    }, 1300),
  ];

  void (async () => {
    try {
      const payload = await infer(request);
      if (cancelled || runRef.current !== runId) return;
      setStage("done");
      successTimer = schedule(() => {
        if (cancelled || runRef.current !== runId) return;
        onSuccess(payload);
      }, 350);
    } catch (error) {
      if (cancelled || runRef.current !== runId) return;
      setStage("error");
      onFailure(error instanceof Error ? error.message : String(error));
    }
  })();

  return () => {
    cancelled = true;
    stageTimers.forEach((timer) => clearSchedule(timer));
    if (successTimer !== null) clearSchedule(successTimer);
  };
}
