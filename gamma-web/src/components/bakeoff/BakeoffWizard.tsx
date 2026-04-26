import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { createBakeoff, useBakeoff, usePatchTasks, useRunBakeoff } from "../../lib/bakeoff";
import { useOpenRouterModels } from "../../lib/openrouter";
import { TaskReviewList } from "../wizard/TaskReviewList";

export function BakeoffWizard() {
  const navigate = useNavigate();
  const { data: catalog } = useOpenRouterModels();
  const [step, setStep] = useState(1);
  const [repoUrl, setRepoUrl] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [evaluator, setEvaluator] = useState<string>("rubric");
  const [bakeoffId, setBakeoffId] = useState<string | null>(null);

  const { data: bakeoff } = useBakeoff(bakeoffId ?? undefined);
  const patchTasks = usePatchTasks(bakeoffId ?? "");
  const runMut = useRunBakeoff(bakeoffId ?? "");

  async function onSubmitStep1() {
    const body = await createBakeoff({ source: "codebase", repo_url: repoUrl, models, evaluator });
    setBakeoffId(body.id);
    setStep(2);
  }

  async function onCommitTasks() {
    setStep(4);
  }

  async function onRun() {
    await runMut.mutateAsync();
    if (bakeoffId) navigate(`/bakeoff/${bakeoffId}`);
  }

  return (
    <div className="bakeoff-wizard" style={{ maxWidth: 720, margin: "0 auto" }}>
      <h2>Bake-off</h2>
      <ol style={{ display: "flex", gap: 16 }}>
        <li style={{ fontWeight: step === 1 ? "bold" : "normal" }}>1. Repo + models + evaluator</li>
        <li style={{ fontWeight: step === 2 ? "bold" : "normal" }}>2. Review tasks</li>
        <li style={{ fontWeight: step === 4 ? "bold" : "normal" }}>3. Confirm</li>
      </ol>

      {step === 1 && (
        <div>
          <label>Repository (HTTPS git URL)</label>
          <input value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)}
                 placeholder="https://github.com/owner/repo" style={{ width: "100%" }} />
          <label style={{ marginTop: 12 }}>Models</label>
          <select multiple value={models}
                  onChange={(e) => setModels(Array.from(e.target.selectedOptions, o => o.value))}
                  style={{ width: "100%", height: 200 }}>
            {(catalog ?? []).map(m => (
              <option key={m.id} value={m.id}>{m.id}</option>
            ))}
          </select>
          <label style={{ marginTop: 12 }}>Evaluator</label>
          <select value={evaluator} onChange={(e) => setEvaluator(e.target.value)} style={{ width: "100%" }}>
            <option value="rubric">Rubric (single LLM judge — cheaper, ~$0.005/cell)</option>
            <option value="council">Council (10–30 cheap LLMs — lower variance, ~$0.05/cell)</option>
          </select>
          <button onClick={onSubmitStep1} disabled={!repoUrl || models.length === 0}
                  style={{ marginTop: 12 }}>
            Propose tasks
          </button>
        </div>
      )}

      {step === 2 && bakeoff && (
        <div>
          {bakeoff.status === "proposing" && <p>Reading repo + proposing tasks…</p>}
          {bakeoff.status === "ready" && (
            <>
              <TaskReviewList
                bakeoffId={bakeoff.id}
                tasks={bakeoff.tasks}
                onUpdate={(updates: any) => patchTasks.mutate(updates)}
              />
              <button onClick={onCommitTasks}>Continue</button>
            </>
          )}
          {bakeoff.status === "error" && <p style={{ color: "red" }}>Error: {bakeoff.error}</p>}
        </div>
      )}

      {step === 4 && bakeoff && (
        <div>
          <h3>Confirm</h3>
          <p>{bakeoff.tasks.filter(t => t.accepted).length} accepted tasks × {bakeoff.models.length} models</p>
          <p>Evaluator: {evaluator}</p>
          <p>Estimated cost: ${(bakeoff.tasks.length * bakeoff.models.length * (evaluator === "council" ? 0.05 : 0.005)).toFixed(2)}</p>
          <button onClick={onRun} disabled={runMut.isPending}>Start bake-off</button>
        </div>
      )}
    </div>
  );
}
