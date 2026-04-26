import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import ModelPicker from "./ModelPicker";
import {
  buildBakeoffRequestFromUnified,
  buildLoopRequestFromUnified,
  type UnifiedAction,
  type UnifiedWizardState,
} from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepConfirm({ state, dispatch }: Props) {
  const navigate = useNavigate();

  const submit = useMutation({
    mutationFn: async () => {
      dispatch({ type: "SUBMIT_START" });
      if (state.goal === "optimize") {
        const req = buildLoopRequestFromUnified(state);
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const { loop_id } = await api.createLoop(req as any);
        await api.startLoop(loop_id);
        return { goal: "optimize" as const, id: loop_id };
      }
      const req = buildBakeoffRequestFromUnified(state);
      const created = await api.createBakeoff(req);
      if (created.status === "ready") await api.runBakeoff(created.id);
      return { goal: "compare" as const, id: created.id };
    },
    onSuccess: (result) => navigate(`/runs/${result.id}`),
    onError: (err) => dispatch({ type: "SUBMIT_FAILURE", error: String(err) }),
  });

  const canCreate =
    (state.goal === "optimize" || state.models.length > 0) && !submit.isPending;

  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>{state.goal === "optimize" ? "budget · confirm" : "models · confirm"}</h2>
        <p>
          {state.goal === "optimize"
            ? "we run the optimize loop using your eval batch and rubric."
            : "pick the LLMs to compare. we run every (model × task) cell against your rubric."}
        </p>
      </div>
      <div className="wizard-card-body">
        {state.goal === "optimize" ? (
          <div className="field">
            <span className="field-label">budget</span>
            <div style={{ display: "flex", gap: 12 }}>
              <label>
                <span className="field-label" style={{ fontSize: 10 }}>max iterations</span>
                <input
                  type="number"
                  className="input"
                  style={{ width: 80 }}
                  value={state.budget.max_iters}
                  min={1}
                  max={100}
                  onChange={(e) =>
                    dispatch({
                      type: "SET_BUDGET",
                      budget: { ...state.budget, max_iters: Number(e.target.value) },
                    })
                  }
                />
              </label>
              <label>
                <span className="field-label" style={{ fontSize: 10 }}>cost cap ($)</span>
                <input
                  type="number"
                  className="input"
                  style={{ width: 80 }}
                  value={state.budget.usd_cap}
                  min={1}
                  max={200}
                  onChange={(e) =>
                    dispatch({
                      type: "SET_BUDGET",
                      budget: { ...state.budget, usd_cap: Number(e.target.value) },
                    })
                  }
                />
              </label>
            </div>
          </div>
        ) : (
          <div className="field">
            <span className="field-label">models</span>
            <ModelPicker
              selected={state.models}
              onChange={(models: string[]) => dispatch({ type: "SET_MODELS", models })}
            />
          </div>
        )}

        <div className="field">
          <span className="field-label">summary</span>
          <ul className="muted">
            <li>source: {state.source}</li>
            <li>
              {state.tasks.filter((t) => t.accepted).length} tasks ·{" "}
              {state.rubric.criteria.length} criteria
            </li>
            <li>{state.calibration.length} calibration anchors</li>
            {state.goal === "compare" && (
              <li>
                {state.models.length} models →{" "}
                {state.tasks.filter((t) => t.accepted).length * state.models.length} cells total
              </li>
            )}
            {state.goal === "optimize" && (
              <li>
                budget: {state.budget.max_iters} iters · ${state.budget.usd_cap} cap
              </li>
            )}
          </ul>
        </div>

        <div className="field">
          <button
            type="button"
            className="btn-primary"
            onClick={() => submit.mutate()}
            disabled={!canCreate}
          >
            {submit.isPending
              ? "creating…"
              : state.goal === "optimize"
              ? "start loop ▸"
              : "create & start"}
          </button>
          {submit.error && (
            <p className="error">create failed: {String(submit.error)} · retry</p>
          )}
        </div>
      </div>
    </div>
  );
}
