import { useEffect } from "react";

interface Props {
  description: string;
  valuesText: string;
  onDescription: (v: string) => void;
  onValues: (v: string) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
}

interface Preset {
  id: string;
  label: string;
  description: string;
  values: string;
}

const PRESETS: Preset[] = [
  {
    id: "humor",
    label: "humor",
    description:
      "I want an agent that writes funny dark humor jokes — single-paragraph captions for everyday topics.",
    values: "wordplay over puns, darkness without cruelty, brevity",
  },
  {
    id: "coder",
    label: "coder",
    description:
      "I want an agent that solves Python coding interview problems — given a prompt, return runnable code that passes the tests.",
    values: "correctness first, idiomatic Python, minimal cleverness",
  },
  {
    id: "rag",
    label: "rag",
    description:
      "I want an agent that answers questions over a Wikipedia-shaped corpus — multi-hop reasoning with citations.",
    values: "factual accuracy, citation precision, no hallucinated sources",
  },
];

export default function Step1Describe({
  description,
  valuesText,
  onDescription,
  onValues,
  onContinue,
  onBack,
  canContinue,
}: Props) {
  // Cmd/Ctrl-Enter shortcut to advance.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canContinue) {
        e.preventDefault();
        onContinue();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canContinue, onContinue]);

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">describe the agent you want</h1>
      <p className="wizard-sub">
        plain language. one paragraph is fine. tell us what the agent does and what it isn't.
      </p>

      <div className="field">
        <label className="field-label" htmlFor="wizard-desc">
          description <span className="required">*</span>
        </label>
        <textarea
          id="wizard-desc"
          className="textarea"
          rows={5}
          value={description}
          placeholder="I want an agent that …"
          onChange={(e) => onDescription(e.target.value)}
        />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="wizard-values">
          what do you value most? (optional but encouraged)
        </label>
        <textarea
          id="wizard-values"
          className="textarea"
          rows={3}
          value={valuesText}
          placeholder="e.g. wordplay over puns, brevity, darkness without cruelty"
          onChange={(e) => onValues(e.target.value)}
        />
      </div>

      <div className="field">
        <div className="field-label">prefill from a reference agent</div>
        <div className="wizard-presets">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className="wizard-preset-btn"
              onClick={() => {
                onDescription(p.description);
                onValues(p.values);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
        <p className="wizard-helper">
          clicking prefills the textareas above. it doesn't branch the runtime — your loop still
          uses your description.
        </p>
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>
          ← back
        </button>
        <button type="button" className="btn-primary" disabled={!canContinue} onClick={onContinue}>
          continue →
        </button>
      </div>
    </div>
  );
}
