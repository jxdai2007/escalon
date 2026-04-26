import { useEffect, useRef, useState } from "react";

import { expandTasks } from "../../lib/bakeoff";
import type { BakeoffTaskInput } from "../../lib/types";

interface Props {
  description: string;
  valuesText: string;
  tasks: BakeoffTaskInput[];
  onTasks: (tasks: BakeoffTaskInput[]) => void;
  onToggleAccepted: (id: string) => void;
  onContinue: () => void;
  onBack: () => void;
  canContinue: boolean;
  validationReason?: string;
}

export default function Step2IntentTasks({
  description, valuesText, tasks,
  onTasks, onToggleAccepted,
  onContinue, onBack, canContinue, validationReason,
}: Props) {
  const fired = useRef(false);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">(
    tasks.length > 0 ? "ready" : "idle",
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (fired.current) return;
    if (tasks.length > 0) {
      // User came back — reuse already-fetched tasks.
      setStatus("ready");
      return;
    }
    fired.current = true;
    runExpand();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function runExpand() {
    setStatus("loading");
    setError(null);
    try {
      const res = await expandTasks({
        description,
        values_text: valuesText || null,
      });
      onTasks(res.tasks);
      setStatus("ready");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setStatus("error");
    }
  }

  function retry() {
    fired.current = false;
    runExpand();
  }

  if (status === "loading") {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">proposing tasks…</h1>
        <p className="wizard-sub">an LLM is reading your description and generating representative tasks.</p>
        <div className="spinner" aria-busy="true" />
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="wizard-step">
        <h1 className="wizard-h1">task expansion failed</h1>
        <p className="wizard-sub" style={{ color: "#ff5a5a" }}>{error}</p>
        <div className="wizard-footer">
          <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
          <button type="button" className="btn-primary" onClick={retry}>retry</button>
        </div>
      </div>
    );
  }

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">review proposed tasks</h1>
      <p className="wizard-sub">
        toggle the tasks you want in the bake-off. the matrix runs across all
        accepted ones × your picked models.
      </p>

      <div className="task-review-list">
        {tasks.map((t) => (
          <label key={t.id} className={`task-review-row ${t.accepted ? "accepted" : "rejected"}`}>
            <input
              type="checkbox"
              checked={t.accepted}
              onChange={() => onToggleAccepted(t.id)}
            />
            <div>
              <div className="task-review-title">{t.title}</div>
              <div className="task-review-input">{t.input}</div>
            </div>
          </label>
        ))}
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>← back</button>
        <button
          type="button"
          className="btn-primary"
          disabled={!canContinue}
          onClick={onContinue}
          title={canContinue ? undefined : validationReason}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
