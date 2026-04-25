import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useLoopStore } from "../../store/useLoopStore";
import type { AgentVersion } from "../../lib/types";

type Source = "reference" | "paste" | "describe";

export default function Step1Agent({ onNext }: { onNext: () => void }) {
  const wizardDraft = useLoopStore((s) => s.wizardDraft);
  const setWizardDraft = useLoopStore((s) => s.setWizardDraft);

  const [source, setSource] = useState<Source>("reference");
  const [selectedId, setSelectedId] = useState<string>(
    wizardDraft.agent?.spec.agent_id ?? "",
  );
  const [taskDesc, setTaskDesc] = useState<string>(
    wizardDraft.agent?.spec.task_description ?? "",
  );
  const [pastedCode, setPastedCode] = useState<string>(
    (wizardDraft.agent?.spec.meta?.code as string) ?? "",
  );

  const { data } = useQuery({
    queryKey: ["reference-agents"],
    queryFn: api.listReferenceAgents,
  });
  const agents = data?.agents ?? [];

  const buildAgent = (
    agent_id: string,
    archetype: AgentVersion["spec"]["archetype"],
    task_description: string,
    meta: Record<string, unknown> = {},
  ): AgentVersion => ({
    id: "baseline",
    spec: {
      agent_id,
      archetype,
      task_description,
      blocks: [],
      tools: [],
      meta,
    },
    score: 0,
    layer: 0,
    arch_profile: null,
  });

  const selectReference = (agent_id: string) => {
    const ref = agents.find((a) => a.agent_id === agent_id);
    if (!ref) return;
    setSelectedId(agent_id);
    setTaskDesc(ref.task_description);
    setWizardDraft({
      agent: buildAgent(ref.agent_id, ref.archetype, ref.task_description),
      eval_batch: ref.default_eval_batch,
      rubric: {
        criteria: [
          {
            name: "quality",
            description: "overall output quality vs ideal",
            weight: 1,
          },
        ],
      },
    });
  };

  const canNext = Boolean(wizardDraft.agent) && taskDesc.trim().length > 0;

  return (
    <div className="space-y-5">
      <div>
        <h3 className="font-mono text-base">agent</h3>
        <p className="text-xs text-text-muted mt-1">
          start from a reference, paste code, or describe only.
        </p>
      </div>

      <fieldset>
        <legend className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
          source
        </legend>
        <div className="space-y-1.5">
          {(
            [
              ["reference", "Pick reference agent"],
              ["paste", "Paste code"],
              ["describe", "Describe only"],
            ] as [Source, string][]
          ).map(([val, label]) => (
            <label
              key={val}
              className="flex items-center gap-2 text-sm cursor-pointer"
            >
              <input
                type="radio"
                name="source"
                value={val}
                checked={source === val}
                onChange={() => setSource(val)}
                className="accent-[color:var(--color-accent)]"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      {source === "reference" && (
        <div>
          <label className="text-[11px] uppercase tracking-wider text-text-muted">
            reference
          </label>
          <select
            value={selectedId}
            onChange={(e) => selectReference(e.target.value)}
            className="w-full mt-1.5 bg-bg border border-border rounded px-3 py-2 font-mono text-sm focus:outline-none focus:border-accent"
          >
            <option value="">choose…</option>
            {agents.map((a) => (
              <option key={a.agent_id} value={a.agent_id}>
                {a.agent_id} · {a.archetype}
              </option>
            ))}
          </select>
        </div>
      )}

      {source === "paste" && (
        <div>
          <label className="text-[11px] uppercase tracking-wider text-text-muted">
            code
          </label>
          <textarea
            value={pastedCode}
            onChange={(e) => {
              setPastedCode(e.target.value);
              setWizardDraft({
                agent: buildAgent("pasted", "solo", taskDesc, {
                  code: e.target.value,
                }),
                eval_batch: [],
                rubric: {
                  criteria: [
                    {
                      name: "quality",
                      description: "overall output quality",
                      weight: 1,
                    },
                  ],
                },
              });
            }}
            placeholder="# paste agent code here…"
            className="w-full mt-1.5 min-h-[220px] bg-bg border border-border rounded px-3 py-2 font-mono text-xs focus:outline-none focus:border-accent"
          />
        </div>
      )}

      <div>
        <label className="text-[11px] uppercase tracking-wider text-text-muted">
          task description
        </label>
        <textarea
          value={taskDesc}
          onChange={(e) => {
            setTaskDesc(e.target.value);
            if (wizardDraft.agent) {
              setWizardDraft({
                agent: {
                  ...wizardDraft.agent,
                  spec: {
                    ...wizardDraft.agent.spec,
                    task_description: e.target.value,
                  },
                },
              });
            } else if (source === "describe") {
              setWizardDraft({
                agent: buildAgent("described", "solo", e.target.value),
                eval_batch: [],
                rubric: {
                  criteria: [
                    {
                      name: "quality",
                      description: "overall output quality",
                      weight: 1,
                    },
                  ],
                },
              });
            }
          }}
          rows={4}
          placeholder="what does this agent do?"
          className="w-full mt-1.5 bg-bg border border-border rounded px-3 py-2 text-sm focus:outline-none focus:border-accent"
        />
      </div>

      <div className="flex items-center justify-between pt-2">
        <button
          type="button"
          onClick={() => {
            if (agents.length > 0) {
              selectReference(agents[0].agent_id);
              onNext();
            }
          }}
          className="text-xs text-accent hover:underline"
        >
          skip & use defaults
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
