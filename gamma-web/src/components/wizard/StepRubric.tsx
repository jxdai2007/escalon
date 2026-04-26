import RubricEditor from "./RubricEditor";
import type { UnifiedAction, UnifiedWizardState } from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

export function StepRubric({ state, dispatch }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>scoring rubric</h2>
        <p>what counts as a good answer? edit, add, or reweight criteria.</p>
      </div>
      <div className="wizard-card-body">
        <RubricEditor
          criteria={state.rubric.criteria as any}
          onChange={(criteria: any) => dispatch({ type: "SET_RUBRIC_CRITERIA", criteria })}
        />
      </div>
    </div>
  );
}
