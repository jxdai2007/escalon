import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import ModelPicker from "./ModelPicker";
import {
  buildBakeoffRequestFromUnified,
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
      const req = buildBakeoffRequestFromUnified(state);
      const created = await api.createBakeoff(req);
      if (created.status === "ready") {
        await api.runBakeoff(created.id);
      }
      return created;
    },
    onSuccess: (created) => navigate(`/runs/${created.id}`),
    onError: (err) => dispatch({ type: "SUBMIT_FAILURE", error: String(err) }),
  });

  const canCreate = state.models.length > 0 && !submit.isPending;

  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>models &amp; confirm</h2>
        <p>pick the LLMs to compare. we run every (model × task) cell against your rubric.</p>
      </div>
      <div className="wizard-card-body">
        <div className="field">
          <span className="field-label">models</span>
          <ModelPicker
            selected={state.models}
            onChange={(models: string[]) => dispatch({ type: "SET_MODELS", models })}
          />
        </div>

        <div className="field">
          <span className="field-label">summary</span>
          <ul className="muted">
            <li>source: {state.source}</li>
            <li>{state.tasks.filter((t) => t.accepted).length} tasks · {state.rubric.criteria.length} criteria</li>
            <li>{state.calibration.length} calibration anchors</li>
            <li>{state.models.length} models → {state.tasks.filter((t) => t.accepted).length * state.models.length} cells total</li>
          </ul>
        </div>

        <div className="field">
          <button type="button" className="btn-primary" onClick={() => submit.mutate()} disabled={!canCreate}>
            {submit.isPending ? "creating…" : "create & start"}
          </button>
          {submit.error && <p className="error">create failed: {String(submit.error)} · retry</p>}
        </div>
      </div>
    </div>
  );
}
