import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Pill } from "@/components/primitives";
import { api } from "@/lib/api";
import { STRATEGY_CATALOG, FORBIDDEN_RULES } from "@/lib/escalon-data";
import {
  strategyBackend,
  type AgentSource,
  type Archetype,
  type DatasetMatch,
  type EvalSource,
  type LoopConfig,
  type ReferenceAgent,
} from "@/lib/types";
import { useUIStore } from "@/store/useUIStore";
import Step1Agent, { type Step1AgentValue } from "../components/wizard/Step1Agent";

const STRATEGY_LIST = Object.entries(STRATEGY_CATALOG).map(([name, info]) => ({
  id: name,
  name,
  desc: info.description.split(".")[0],
  safe: info.safety === "always",
  warn:
    info.safety === "conditional"
      ? `forbidden when: ${Object.keys(FORBIDDEN_RULES[name] ?? {}).join(", ")}`
      : null,
}));

const ARCHETYPES: { id: Archetype; icon: string; name: string; desc: string }[] = [
  { id: "solo", icon: "○", name: "solo", desc: "1 prompt, no tools" },
  { id: "multi-agent", icon: "⊞", name: "multi-agent", desc: "blocks: planner → coder → tester" },
  { id: "tool-heavy", icon: "⌬", name: "tool-heavy", desc: "tools dominate the loop" },
  { id: "rag-heavy", icon: "≡", name: "rag-heavy", desc: "retrieval is central" },
];

export default function NewLoopPage() {
  const navigate = useNavigate();
  const showToast = useUIStore((s) => s.showToast);
  const [step, setStep] = useState(1);

  // Step 1: agent
  const [agentName, setAgentName] = useState("humaneval-coder-3agent");
  const [agentArchetype, setAgentArchetype] = useState<Archetype>("multi-agent");
  const [taskDescription, setTaskDescription] = useState(
    "Solve HumanEval programming problems. Plan → code → test.",
  );
  const [referenceId, setReferenceId] = useState<string | null>("coder");

  const refsQ = useQuery({
    queryKey: ["reference-agents"],
    queryFn: () => api.listReferenceAgents(),
  });
  const refs: ReferenceAgent[] = refsQ.data?.agents ?? [];

  const onPickReference = (a: ReferenceAgent) => {
    setReferenceId(a.id);
    setAgentName(a.name);
    setAgentArchetype(a.archetype);
    setTaskDescription(a.task_description);
  };

  // Step 1: rubric + model picker (managed by Step1Agent, mirrored here for submit)
  const [step1Config, setStep1Config] = useState<Step1AgentValue | null>(null);

  // v2 custom-path fields (sent only when not using a reference agent)
  const [blockPrompt, setBlockPrompt] = useState("");
  const [styleExamples, setStyleExamples] = useState<string>("");  // newline-separated
  const [badExamples, setBadExamples] = useState<string>("");      // newline-separated
  const [valuesText, setValuesText] = useState("");
  const [manualRowsText, setManualRowsText] = useState("");        // newline-separated

  // Step 2: eval
  const [evalKind, setEvalKind] = useState<"dataset" | "manual">("dataset");
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [datasetMatches, setDatasetMatches] = useState<DatasetMatch[]>([]);
  const matchM = useMutation({
    mutationFn: (task: string) => api.matchDatasets(task),
    onSuccess: (res) => {
      setDatasetMatches(res.matches);
      if (res.matches[0]) setDatasetId(res.matches[0].dataset_id);
    },
    onError: (e: Error) => showToast(`match failed: ${e.message}`, "error"),
  });
  const [strategiesPicked, setStrategiesPicked] = useState<string[]>([
    "prompt-rewrite",
    "critic-insert",
    "self-consistency",
  ]);
  const toggleStrategy = (id: string) =>
    setStrategiesPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  // Step 3: budget
  const [budget, setBudget] = useState(50);
  const [maxIters, setMaxIters] = useState(60);
  const [parallel, setParallel] = useState(3);

  const createM = useMutation({
    mutationFn: (cfg: LoopConfig) => api.createLoop(cfg),
    onSuccess: async ({ loop_id }) => {
      try {
        await api.startLoop(loop_id);
      } catch {
        /* fine — already running */
      }
      showToast(`loop ${agentName} started`, "success");
      navigate(`/loops/${loop_id}`);
    },
    onError: (e: Error) => showToast(`create failed: ${e.message}`, "error"),
  });

  const submit = () => {
    const source: AgentSource = referenceId
      ? { kind: "reference", agent_id: referenceId }
      : {
          kind: "describe",
          description: taskDescription,
          ...(blockPrompt.trim() ? { block_prompt: blockPrompt.trim() } : {}),
        };
    const parsedRows: { input: string }[] = manualRowsText
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.length > 0)
      .map((line) => ({ input: line }));
    const evalSource: EvalSource = datasetId
      ? { kind: "dataset", dataset_id: datasetId }
      : { kind: "manual", rows: parsedRows };
    const styleArr = styleExamples.split("\n").map(s => s.trim()).filter(Boolean);
    const badArr = badExamples.split("\n").map(s => s.trim()).filter(Boolean);
    const cfg: LoopConfig = {
      name: agentName,
      agent_archetype: agentArchetype,
      task_description: taskDescription,
      source,
      eval_source: evalSource,
      strategies: strategiesPicked.map(strategyBackend),
      budget: { usd_cap: budget, max_iters: maxIters, parallel },
      ...(styleArr.length ? { style_examples: styleArr } : {}),
      ...(badArr.length ? { bad_examples: badArr } : {}),
      ...(valuesText.trim() ? { values_text: valuesText.trim() } : {}),
      ...(step1Config?.rubric ? { rubric: step1Config.rubric } : {}),
      ...(step1Config?.models ? { models: step1Config.models } : {}),
    };
    createM.mutate(cfg);
  };

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "loops", "new"]}/>
      <div className="wizard-shell">
        <div className="wizard">
          <div className="wizard-header">
            <h1>new loop</h1>
            <p>register an agent, point it at eval data, set a budget. Escalon takes it from there.</p>
          </div>

          <div className="wizard-progress">
            <div className={`step ${step > 1 ? "done" : step === 1 ? "active" : ""}`} onClick={() => setStep(1)} style={{cursor: "pointer"}}>
              <div className="num">{step > 1 ? "✓" : "1"}</div><span className="label">agent</span>
            </div>
            <div className={`bar ${step > 1 ? "filled" : ""}`}/>
            <div className={`step ${step > 2 ? "done" : step === 2 ? "active" : ""}`} onClick={() => step >= 2 && setStep(2)} style={{cursor: step >= 2 ? "pointer" : "default"}}>
              <div className="num">{step > 2 ? "✓" : "2"}</div><span className="label">eval data</span>
            </div>
            <div className={`bar ${step > 2 ? "filled" : ""}`}/>
            <div className={`step ${step === 3 ? "active" : ""}`} onClick={() => step >= 3 && setStep(3)} style={{cursor: step >= 3 ? "pointer" : "default"}}>
              <div className="num">3</div><span className="label">budget</span>
            </div>
          </div>

          {step === 1 && (
            <div className="wizard-card">
              <div className="wizard-card-head">
                <h2>register your agent</h2>
                <p>pick a reference agent to bootstrap, or fill in a custom task description.</p>
              </div>
              <div className="wizard-card-body">
                <div className="field">
                  <div className="field-label">reference agent</div>
                  <div className="radio-grid">
                    {refs.map((a) => (
                      <div
                        key={a.id}
                        className={`radio-card ${referenceId === a.id ? "selected" : ""}`}
                        onClick={() => onPickReference(a)}
                      >
                        <div className="top">
                          <div className="icon">{a.archetype === "solo" ? "○" : a.archetype === "multi-agent" ? "⊞" : "⌬"}</div>
                          {referenceId === a.id && <span style={{color: "var(--color-accent)", fontSize: 14}}>✓</span>}
                        </div>
                        <div className="name">{a.name}</div>
                        <div className="desc">{a.archetype} · {a.blocks.join(" → ")}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="field">
                  <div className="field-label">loop name</div>
                  <input className="input" value={agentName} onChange={(e) => setAgentName(e.target.value)}/>
                </div>
                <div className="field">
                  <div className="field-label">task description</div>
                  <textarea
                    className="textarea"
                    rows={3}
                    value={taskDescription}
                    onChange={(e) => { setTaskDescription(e.target.value); setReferenceId(null); }}
                  />
                  <div className="field-help">used to match datasets and compose the AdaRubric.</div>
                </div>
                {!referenceId && (
                  <>
                    <div className="field">
                      <div className="field-label">system prompt (optional — leave blank to auto-infer)</div>
                      <textarea
                        className="textarea"
                        rows={4}
                        placeholder="You are a [...] who [...]. Constraints: [...]. Output format: [...]."
                        value={blockPrompt}
                        onChange={(e) => setBlockPrompt(e.target.value)}
                      />
                      <div className="field-help">if blank, the pipeline will infer one from your description.</div>
                    </div>
                    <div className="field">
                      <div className="field-label">examples you like (one per line — baked in as style anchors)</div>
                      <textarea
                        className="textarea"
                        rows={4}
                        placeholder={"e.g. an output you'd score 5/5"}
                        value={styleExamples}
                        onChange={(e) => setStyleExamples(e.target.value)}
                      />
                    </div>
                    <div className="field">
                      <div className="field-label">examples you DON'T like (one per line — optional, sharpens calibration)</div>
                      <textarea
                        className="textarea"
                        rows={3}
                        placeholder={"e.g. an output you'd score 1/5"}
                        value={badExamples}
                        onChange={(e) => setBadExamples(e.target.value)}
                      />
                    </div>
                    <div className="field">
                      <div className="field-label">what do you value most? (optional — feeds rubric generation)</div>
                      <input
                        className="input"
                        placeholder="e.g. brevity, surprise, technical accuracy"
                        value={valuesText}
                        onChange={(e) => setValuesText(e.target.value)}
                      />
                    </div>
                  </>
                )}
                <div className="field">
                  <div className="field-label">archetype <Pill variant="accent">auto-detected</Pill></div>
                  <div className="radio-grid">
                    {ARCHETYPES.map((a) => (
                      <div key={a.id} className={`radio-card ${agentArchetype === a.id ? "selected" : ""}`} onClick={() => setAgentArchetype(a.id)}>
                        <div className="top">
                          <div className="icon">{a.icon}</div>
                          {agentArchetype === a.id && <span style={{color: "var(--color-accent)", fontSize: 14}}>✓</span>}
                        </div>
                        <div className="name">{a.name}</div>
                        <div className="desc">{a.desc}</div>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="field">
                  <Step1Agent onChange={setStep1Config} />
                </div>
              </div>
              <div className="wizard-card-foot">
                <button className="btn-ghost" onClick={() => navigate("/loops")}>← cancel</button>
                <button
                  className="btn-primary"
                  style={{width: "auto", padding: "8px 18px"}}
                  onClick={() => {
                    setStep(2);
                    if (datasetMatches.length === 0) matchM.mutate(taskDescription);
                  }}
                >continue → eval data</button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="wizard-card">
              <div className="wizard-card-head">
                <div style={{display: "flex", alignItems: "center", gap: 10, marginBottom: 4}}>
                  <Pill variant="accent">archetype: {agentArchetype}</Pill>
                  <Pill variant="muted">{agentArchetype === "multi-agent" ? "multi-block pipeline" : "single block"}</Pill>
                </div>
                <h2>eval data &amp; rubric</h2>
                <p>20 examples are enough for a stable signal. Escalon will auto-generate the rubric.</p>
              </div>

              <div className="wizard-card-body">
                {!referenceId && (
                  <div className="field">
                    <div className="field-label">input prompts (one per line — agent generates from these)</div>
                    <textarea
                      className="textarea"
                      rows={6}
                      placeholder={"topic: programmers and coffee\ntopic: dating apps\ntopic: deadline anxiety"}
                      value={manualRowsText}
                      onChange={(e) => setManualRowsText(e.target.value)}
                    />
                    <div className="field-help">used as the eval batch. min 3 rows recommended.</div>
                  </div>
                )}
                <div className="field">
                  <div className="field-label">
                    matched datasets
                    <button
                      className="btn-ghost"
                      style={{marginLeft: "auto", padding: "4px 10px"}}
                      onClick={() => matchM.mutate(taskDescription)}
                      disabled={matchM.isPending}
                    >{matchM.isPending ? "matching…" : "↻ rematch"}</button>
                  </div>
                  {matchM.isPending && (
                    <div style={{padding: 12, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)", fontSize: 12}}>
                      matching task → datasets…
                    </div>
                  )}
                  {datasetMatches.length === 0 && !matchM.isPending && (
                    <div style={{padding: 12, color: "var(--color-text-muted)", fontFamily: "var(--font-mono)", fontSize: 12}}>
                      no matches yet. click rematch.
                    </div>
                  )}
                  <div className="radio-grid">
                    {datasetMatches.map((m) => (
                      <div
                        key={m.dataset_id}
                        className={`radio-card ${datasetId === m.dataset_id ? "selected" : ""}`}
                        onClick={() => { setEvalKind("dataset"); setDatasetId(m.dataset_id); }}
                      >
                        <div className="top">
                          <div className="icon">{Math.round(m.similarity * 100)}%</div>
                          {datasetId === m.dataset_id && <span style={{color: "var(--color-accent)", fontSize: 14}}>✓</span>}
                        </div>
                        <div className="name">{m.name}</div>
                        <div className="desc">{m.size} examples · {m.has_ground_truth ? "ground-truth" : "judge-only"}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="field">
                  <div className="field-label">
                    strategy library
                    <span style={{marginLeft: "auto", color: "var(--color-text-muted)", fontSize: 10}}>{strategiesPicked.length} of {STRATEGY_LIST.length} enabled</span>
                  </div>
                  <div style={{display: "flex", flexDirection: "column", gap: 6}}>
                    {STRATEGY_LIST.map((s) => {
                      const sel = strategiesPicked.includes(s.id);
                      return (
                        <div key={s.id} className={`check-row ${sel ? "selected" : ""}`} onClick={() => toggleStrategy(s.id)}>
                          <div className="box">{sel && <svg width="9" height="9" viewBox="0 0 10 10"><path d="M2 5l2 2 4-4" stroke="#060a14" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>}</div>
                          <span className="label">{s.name}</span>
                          <span className="desc" style={{flex: 1}}>{s.desc}</span>
                          {s.warn ? <Pill variant="warn">{s.warn}</Pill> : <Pill variant="mint">always safe</Pill>}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              <div className="wizard-card-foot">
                <button className="btn-ghost" onClick={() => setStep(1)}>← back · agent</button>
                <button
                  className="btn-primary"
                  style={{width: "auto", padding: "8px 18px"}}
                  disabled={strategiesPicked.length === 0 || (!datasetId && manualRowsText.trim().length === 0)}
                  onClick={() => setStep(3)}
                >continue → budget</button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="wizard-card">
              <div className="wizard-card-head">
                <h2>budget &amp; limits</h2>
                <p>caps Escalon will respect. the loop halts automatically if it hits any of them.</p>
              </div>
              <div className="wizard-card-body">
                <div className="budget-row">
                  <div className="budget-card">
                    <div className="label">cost cap</div>
                    <div className="val">${budget}</div>
                    <div className="sub">≈ {Math.round(budget * 350)} judge calls</div>
                    <input type="range" min={5} max={500} step={5} value={budget} onChange={(e) => setBudget(+e.target.value)} style={{width: "100%", marginTop: 8, accentColor: "var(--color-accent)"}}/>
                  </div>
                  <div className="budget-card">
                    <div className="label">max iterations</div>
                    <div className="val">{maxIters}</div>
                    <div className="sub">across all layers</div>
                    <input type="range" min={10} max={200} step={5} value={maxIters} onChange={(e) => setMaxIters(+e.target.value)} style={{width: "100%", marginTop: 8, accentColor: "var(--color-accent)"}}/>
                  </div>
                  <div className="budget-card">
                    <div className="label">parallel branches</div>
                    <div className="val">{parallel}</div>
                    <div className="sub">strategies per layer</div>
                    <input type="range" min={1} max={6} step={1} value={parallel} onChange={(e) => setParallel(+e.target.value)} style={{width: "100%", marginTop: 8, accentColor: "var(--color-accent)"}}/>
                  </div>
                </div>

                <div className="field">
                  <div className="field-label">summary</div>
                  <div className="code-block">
                    <div className="code-bar">
                      <span className="lang"><span style={{color: "var(--color-mint)"}}>●</span> loop.json</span>
                      <span>ready to run</span>
                    </div>
                    <pre className="code-body">{JSON.stringify({
                      name: agentName,
                      archetype: agentArchetype,
                      source: referenceId
                        ? { reference_agent: referenceId }
                        : { description: taskDescription, block_prompt: blockPrompt || "(auto-inferred)" },
                      eval: datasetId ? { dataset_id: datasetId } : { manual_rows: manualRowsText.split("\n").filter(Boolean).length },
                      style_examples: styleExamples.split("\n").filter(Boolean).length,
                      values: valuesText || "(none)",
                      strategies: strategiesPicked.map(strategyBackend),
                      budget: { usd: budget, iters: maxIters, parallel },
                    }, null, 2)}</pre>
                  </div>
                </div>
              </div>
              <div className="wizard-card-foot">
                <button className="btn-ghost" onClick={() => setStep(2)}>← back · eval</button>
                <div style={{display: "flex", alignItems: "center", gap: 12}}>
                  <span style={{fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)"}}>est. cost: <span style={{color: "var(--color-text-primary)"}}>${(budget * 0.018).toFixed(2)}</span> · ~{Math.round(maxIters / 7)} min</span>
                  <button
                    className="btn-primary"
                    style={{width: "auto", padding: "8px 18px", background: "var(--color-mint)", color: "#06112a"}}
                    onClick={submit}
                    disabled={createM.isPending}
                  >{createM.isPending ? "creating…" : "start loop ▸"}</button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
