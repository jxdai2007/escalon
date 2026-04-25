import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useLoopStore } from "../store/useLoopStore";
import { api } from "../lib/api";
import Step1Agent from "../components/wizard/Step1Agent";
import Step2EvalData from "../components/wizard/Step2EvalData";
import Step3Budget from "../components/wizard/Step3Budget";
import type { LoopConfig } from "../lib/types";

export default function NewLoop() {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [error, setError] = useState<string | null>(null);
  const wizardDraft = useLoopStore((s) => s.wizardDraft);
  const clearWizardDraft = useLoopStore((s) => s.clearWizardDraft);
  const navigate = useNavigate();

  const start = async () => {
    setError(null);
    if (
      !wizardDraft.agent ||
      !wizardDraft.eval_batch ||
      !wizardDraft.rubric ||
      !wizardDraft.budget
    ) {
      setError("wizard incomplete — missing agent, eval data, rubric, or budget");
      return;
    }
    try {
      const cfg = {
        ...wizardDraft,
        strategy_library: wizardDraft.strategy_library ?? [
          "prompt_rewrite",
          "self_refine",
          "critic_insert",
          "context_compress",
          "self_consistency",
        ],
        mode: wizardDraft.mode ?? "one_shot",
      } as LoopConfig;
      const { loop_id } = await api.createLoop(cfg);
      await api.startLoop(loop_id);
      clearWizardDraft();
      navigate(`/loops/${loop_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="flex-1 overflow-auto">
      <div className="max-w-2xl mx-auto px-6 py-8">
        <h1 className="font-mono text-2xl">new loop</h1>
        <p className="text-[11px] uppercase tracking-wider text-text-muted mt-1">
          step {step} of 3
        </p>
        <div className="flex gap-1 mt-3 mb-8">
          {[1, 2, 3].map((s) => (
            <div
              key={s}
              className={`h-1 flex-1 rounded transition-colors ${
                s <= step ? "bg-accent" : "bg-border"
              }`}
            />
          ))}
        </div>

        <div className="border border-border bg-surface rounded p-6">
          {step === 1 && <Step1Agent onNext={() => setStep(2)} />}
          {step === 2 && (
            <Step2EvalData
              onNext={() => setStep(3)}
              onBack={() => setStep(1)}
            />
          )}
          {step === 3 && <Step3Budget onStart={start} onBack={() => setStep(2)} />}
        </div>

        {error && (
          <p className="text-[color:var(--color-status-rejected)] text-xs mt-4 font-mono">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
