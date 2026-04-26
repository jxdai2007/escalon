interface Props {
  description: string;
  valuesText: string;
  onDescription: (v: string) => void;
  onValues: (v: string) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
}

export default function Step1IntentCompare({
  description, valuesText,
  onDescription, onValues,
  onContinue, onBack, canContinue,
}: Props) {
  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">describe what you want to compare</h1>
      <p className="wizard-sub">
        plain language. we'll have an LLM propose representative tasks. you
        review and accept the ones you want, then we run the matrix.
      </p>

      <div className="field">
        <label className="field-label" htmlFor="ic-desc">
          description <span className="required">*</span>
        </label>
        <textarea
          id="ic-desc"
          className="textarea"
          rows={5}
          value={description}
          placeholder="I want to compare models on writing dark humor jokes…"
          onChange={(e) => onDescription(e.target.value)}
        />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="ic-values">
          what do you value most? (optional)
        </label>
        <textarea
          id="ic-values"
          className="textarea"
          rows={3}
          value={valuesText}
          placeholder="e.g. brevity, no cruelty, no telegraphed punchlines"
          onChange={(e) => onValues(e.target.value)}
        />
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
        >
          propose tasks →
        </button>
      </div>
    </div>
  );
}
