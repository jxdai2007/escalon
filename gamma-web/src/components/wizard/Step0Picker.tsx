import type { WizardGoal, WizardInput } from "./wizard-state";

interface Cell {
  input: WizardInput;
  goal: WizardGoal;
  label: string;
  enabled: boolean;
  badge?: string;
}

const CELLS: Cell[] = [
  { input: "intent", goal: "optimize", label: "intent → optimize", enabled: true },
  { input: "intent", goal: "compare", label: "intent → compare", enabled: false, badge: "P12" },
  { input: "codebase", goal: "compare", label: "codebase → compare", enabled: false, badge: "P12" },
  { input: "task_list", goal: "compare", label: "task list → compare", enabled: false, badge: "P12" },
  { input: "agent", goal: "optimize", label: "agent JSON → optimize", enabled: false, badge: "T2" },
];

interface Props {
  selected: { input: WizardInput; goal: WizardGoal };
  onPick: (input: WizardInput, goal: WizardGoal) => void;
  onContinue: () => void;
}

export default function Step0Picker({ selected, onPick, onContinue }: Props) {
  const isSelected = (c: Cell) => selected.input === c.input && selected.goal === c.goal;
  const selectedEnabled = CELLS.find((c) => isSelected(c))?.enabled ?? false;

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">what are you bringing in?</h1>
      <p className="wizard-sub">
        pick your input × goal. the wizard adapts to the path.
      </p>
      <div className="wizard-picker-grid">
        {CELLS.map((c) => (
          <button
            type="button"
            key={`${c.input}:${c.goal}`}
            className={`wizard-picker-cell ${isSelected(c) ? "selected" : ""} ${
              c.enabled ? "" : "disabled"
            }`}
            disabled={!c.enabled}
            onClick={() => c.enabled && onPick(c.input, c.goal)}
          >
            <div className="wizard-picker-label">{c.label}</div>
            {c.badge && <span className="wizard-picker-badge">{c.badge}</span>}
          </button>
        ))}
      </div>
      <div className="wizard-footer">
        <button
          type="button"
          className="btn-primary"
          disabled={!selectedEnabled}
          onClick={onContinue}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
