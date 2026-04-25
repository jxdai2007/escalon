import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useLoopStore } from "../../store/useLoopStore";

interface Row {
  input: string;
  ideal_output: string;
  [key: string]: unknown;
}

const EMPTY_ROW: Row = { input: "", ideal_output: "" };

export default function Step2EvalData({
  onNext,
  onBack,
}: {
  onNext: () => void;
  onBack: () => void;
}) {
  const wizardDraft = useLoopStore((s) => s.wizardDraft);
  const setWizardDraft = useLoopStore((s) => s.setWizardDraft);

  const taskDesc = wizardDraft.agent?.spec.task_description ?? "";
  const existing = wizardDraft.eval_batch ?? [];
  const hasExisting = existing.length > 0;

  const { data } = useQuery({
    queryKey: ["datasets-match", taskDesc],
    queryFn: () => api.matchDatasets(taskDesc),
    enabled: taskDesc.length >= 4,
  });
  const matches = data?.matches ?? [];

  const [mode, setMode] = useState<"match" | "manual">(
    hasExisting ? "match" : matches.length > 0 ? "match" : "manual",
  );
  const [rows, setRows] = useState<Row[]>(
    hasExisting && !isMatchedDataset(existing)
      ? (existing as unknown as Row[])
      : Array(5).fill({ ...EMPTY_ROW }),
  );

  useEffect(() => {
    if (mode === "manual") {
      const filled = rows.filter(
        (r) => r.input.trim() || r.ideal_output.trim(),
      );
      setWizardDraft({ eval_batch: filled });
    }
  }, [rows, mode, setWizardDraft]);

  const pickMatch = (i: number) => {
    const match = matches[i];
    if (!match) return;
    setWizardDraft({
      eval_batch: [{ dataset_id: match.dataset_id, __match: true }],
    });
  };

  const updateRow = (idx: number, patch: Partial<Row>) => {
    setRows((rs) =>
      rs.map((r, i) => (i === idx ? { ...r, ...patch } : r)),
    );
  };

  const addRow = () => setRows((rs) => [...rs, { ...EMPTY_ROW }]);
  const removeRow = (idx: number) =>
    setRows((rs) => rs.filter((_, i) => i !== idx));

  const filledRows = rows.filter(
    (r) => r.input.trim() && r.ideal_output.trim(),
  );
  const canNext =
    (mode === "match" && (wizardDraft.eval_batch?.length ?? 0) > 0) ||
    (mode === "manual" && filledRows.length >= 1);

  return (
    <div className="space-y-5">
      <div>
        <h3 className="font-mono text-base">eval data</h3>
        <p className="text-xs text-text-muted mt-1">
          how should we score agent outputs?
        </p>
      </div>

      {matches.length > 0 && (
        <div>
          <div className="flex items-center gap-2 mb-2">
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input
                type="radio"
                checked={mode === "match"}
                onChange={() => setMode("match")}
                className="accent-[color:var(--color-accent)]"
              />
              use matched dataset
            </label>
          </div>
          {mode === "match" && (
            <div className="space-y-2 ml-5">
              {matches.slice(0, 3).map((m, i) => (
                <button
                  key={m.dataset_id}
                  onClick={() => pickMatch(i)}
                  className={`w-full text-left border rounded px-3 py-2 font-mono text-xs hover:bg-surface-hover transition-colors ${
                    (wizardDraft.eval_batch?.[0] as Record<string, unknown>)
                      ?.dataset_id === m.dataset_id
                      ? "border-accent"
                      : "border-border"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span>{m.name}</span>
                    <span className="text-text-muted">
                      {m.n_samples.toLocaleString()} samples
                    </span>
                  </div>
                  <p className="text-text-muted mt-0.5">
                    {m.source} · confidence {(m.confidence * 100).toFixed(0)}%
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input
            type="radio"
            checked={mode === "manual"}
            onChange={() => setMode("manual")}
            className="accent-[color:var(--color-accent)]"
          />
          enter examples manually
        </label>
        {mode === "manual" && (
          <div className="mt-3 space-y-2">
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2">
                <input
                  value={r.input}
                  onChange={(e) => updateRow(i, { input: e.target.value })}
                  placeholder="input"
                  className="bg-bg border border-border rounded px-2 py-1.5 font-mono text-xs focus:outline-none focus:border-accent"
                />
                <input
                  value={r.ideal_output}
                  onChange={(e) =>
                    updateRow(i, { ideal_output: e.target.value })
                  }
                  placeholder="ideal output"
                  className="bg-bg border border-border rounded px-2 py-1.5 font-mono text-xs focus:outline-none focus:border-accent"
                />
                <button
                  onClick={() => removeRow(i)}
                  disabled={rows.length <= 1}
                  className="text-text-muted hover:text-text-primary px-2 text-sm disabled:opacity-30"
                  aria-label="remove row"
                >
                  ×
                </button>
              </div>
            ))}
            <button
              onClick={addRow}
              disabled={rows.length >= 20}
              className="text-xs text-accent hover:underline disabled:opacity-40"
            >
              + add row
            </button>
          </div>
        )}
      </div>

      <div className="flex justify-between pt-2">
        <button
          onClick={onBack}
          className="px-4 py-2 border border-border rounded text-sm hover:bg-surface-hover"
        >
          back
        </button>
        <button
          onClick={onNext}
          disabled={!canNext}
          className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded font-medium disabled:opacity-40 disabled:cursor-not-allowed"
        >
          next →
        </button>
      </div>
    </div>
  );
}

function isMatchedDataset(batch: ReadonlyArray<Record<string, unknown>>): boolean {
  return batch.length === 1 && batch[0].__match === true;
}
