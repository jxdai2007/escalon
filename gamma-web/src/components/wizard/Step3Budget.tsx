import { useState } from "react";
import { useLoopStore } from "../../store/useLoopStore";
import type { Budget } from "../../lib/types";

type Preset = "quick" | "standard" | "deep" | "continuous";

const PRESETS: Record<
  Preset,
  { budget: Budget; label: string; sub: string }
> = {
  quick: {
    budget: {
      max_iterations: 5,
      max_cost_usd: 1,
      max_wall_seconds: 15 * 60,
      plateau_patience: 3,
    },
    label: "quick",
    sub: "5 iter · $1 · 15 min",
  },
  standard: {
    budget: {
      max_iterations: 20,
      max_cost_usd: 5,
      max_wall_seconds: 60 * 60,
      plateau_patience: 5,
    },
    label: "standard",
    sub: "20 iter · $5 · 1 h",
  },
  deep: {
    budget: {
      max_iterations: 100,
      max_cost_usd: 25,
      max_wall_seconds: 4 * 60 * 60,
      plateau_patience: 8,
    },
    label: "deep",
    sub: "100 iter · $25 · 4 h",
  },
  continuous: {
    budget: {
      max_iterations: null,
      max_cost_usd: null,
      max_wall_seconds: null,
      plateau_patience: null,
    },
    label: "continuous",
    sub: "no caps",
  },
};

export default function Step3Budget({
  onStart,
  onBack,
}: {
  onStart: () => Promise<void>;
  onBack: () => void;
}) {
  const wizardDraft = useLoopStore((s) => s.wizardDraft);
  const setWizardDraft = useLoopStore((s) => s.setWizardDraft);

  const [preset, setPreset] = useState<Preset>("standard");
  const [custom, setCustom] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const applyPreset = (p: Preset) => {
    setPreset(p);
    setCustom(false);
    setWizardDraft({
      budget: PRESETS[p].budget,
      mode: p === "continuous" ? "continuous" : "one_shot",
    });
  };

  // initialize preset on first render if absent
  if (!wizardDraft.budget) {
    setTimeout(() => applyPreset("standard"), 0);
  }

  const updateCustom = (patch: Partial<Budget>) => {
    const base = wizardDraft.budget ?? PRESETS.standard.budget;
    setWizardDraft({ budget: { ...base, ...patch } });
  };

  const handleStart = async () => {
    setSubmitting(true);
    try {
      await onStart();
    } finally {
      setSubmitting(false);
    }
  };

  const budget = wizardDraft.budget ?? PRESETS.standard.budget;

  return (
    <div className="space-y-5">
      <div>
        <h3 className="font-mono text-base">budget</h3>
        <p className="text-xs text-text-muted mt-1">
          cap the loop's spend and runtime.
        </p>
      </div>

      <fieldset>
        <legend className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
          preset
        </legend>
        <div className="grid grid-cols-2 gap-2">
          {(Object.keys(PRESETS) as Preset[]).map((p) => {
            const def = PRESETS[p];
            return (
              <button
                key={p}
                type="button"
                onClick={() => applyPreset(p)}
                className={`text-left border rounded px-3 py-2.5 transition-colors ${
                  preset === p && !custom
                    ? "border-accent"
                    : "border-border hover:bg-surface-hover"
                }`}
              >
                <div className="font-mono text-sm">{def.label}</div>
                <div className="text-[11px] text-text-muted font-mono mt-0.5">
                  {def.sub}
                </div>
              </button>
            );
          })}
        </div>
      </fieldset>

      <label className="flex items-center gap-2 text-sm cursor-pointer">
        <input
          type="checkbox"
          checked={custom}
          onChange={(e) => setCustom(e.target.checked)}
          className="accent-[color:var(--color-accent)]"
        />
        custom override
      </label>

      {custom && (
        <div className="grid grid-cols-3 gap-3">
          <CustomInput
            label="max iter"
            value={budget.max_iterations}
            onChange={(v) => updateCustom({ max_iterations: v })}
          />
          <CustomInput
            label="max cost $"
            value={budget.max_cost_usd}
            step={0.5}
            onChange={(v) => updateCustom({ max_cost_usd: v })}
          />
          <CustomInput
            label="max wall min"
            value={
              budget.max_wall_seconds !== null
                ? Math.round(budget.max_wall_seconds / 60)
                : null
            }
            onChange={(v) =>
              updateCustom({ max_wall_seconds: v === null ? null : v * 60 })
            }
          />
        </div>
      )}

      <div className="border border-border rounded p-3 bg-bg text-xs font-mono space-y-0.5">
        <p className="text-[11px] uppercase tracking-wider text-text-muted mb-1">
          review
        </p>
        <p>
          agent:{" "}
          <span className="text-text-secondary">
            {wizardDraft.agent?.spec.agent_id ?? "—"}
          </span>
        </p>
        <p>
          eval:{" "}
          <span className="text-text-secondary">
            {wizardDraft.eval_batch?.length ?? 0} examples
          </span>
        </p>
        <p>
          iter cap:{" "}
          <span className="text-text-secondary">
            {budget.max_iterations ?? "∞"}
          </span>
        </p>
        <p>
          cost cap:{" "}
          <span className="text-text-secondary">
            {budget.max_cost_usd !== null
              ? `$${budget.max_cost_usd}`
              : "∞"}
          </span>
        </p>
      </div>

      <div className="flex justify-between pt-2">
        <button
          onClick={onBack}
          disabled={submitting}
          className="px-4 py-2 border border-border rounded text-sm hover:bg-surface-hover disabled:opacity-40"
        >
          back
        </button>
        <button
          onClick={handleStart}
          disabled={submitting || !wizardDraft.agent || !wizardDraft.eval_batch}
          className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded font-medium disabled:opacity-40 disabled:cursor-not-allowed"
        >
          {submitting ? "starting…" : "start loop →"}
        </button>
      </div>
    </div>
  );
}

function CustomInput({
  label,
  value,
  step = 1,
  onChange,
}: {
  label: string;
  value: number | null;
  step?: number;
  onChange: (v: number | null) => void;
}) {
  return (
    <div>
      <label className="text-[11px] uppercase tracking-wider text-text-muted">
        {label}
      </label>
      <input
        type="number"
        step={step}
        value={value ?? ""}
        onChange={(e) => {
          const v = e.target.value === "" ? null : Number(e.target.value);
          onChange(Number.isFinite(v) || v === null ? v : null);
        }}
        className="w-full mt-1 bg-bg border border-border rounded px-2 py-1.5 font-mono text-xs focus:outline-none focus:border-accent"
      />
    </div>
  );
}
