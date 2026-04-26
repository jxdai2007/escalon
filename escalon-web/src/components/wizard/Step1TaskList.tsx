import TaskListInput from "./TaskListInput";
import type { BakeoffTaskInput } from "../../lib/types";

interface Props {
  tasks: BakeoffTaskInput[];
  onTasks: (tasks: BakeoffTaskInput[]) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
}

export default function Step1TaskList({
  tasks, onTasks, onContinue, onBack, canContinue,
}: Props) {
  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">paste your task list</h1>
      <p className="wizard-sub">
        the prompts you want each model to handle. one per blank-line-separated
        entry. each entry is the literal input the agent receives.
      </p>

      <TaskListInput initial={tasks} onChange={onTasks} />

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
