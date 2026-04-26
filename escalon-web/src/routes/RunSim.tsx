// Run Sim — full end-to-end optimization pipeline simulator.
// Ported from app/run-sim.jsx.

import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import AppHeader from "@/components/AppHeader";
import { Sparkline } from "@/components/primitives";
import {
  JUDGE_PANEL,
  PIPELINE_STEPS,
  REFERENCE_AGENTS,
  STRATEGY_CATALOG,
  type DemoReferenceAgent,
} from "@/lib/escalon-data";
import {
  default_picks,
  infer_task_properties,
  type StampedSimEvent,
  type StrategyPick,
} from "@/lib/sim-engine";
import { useSimulation } from "@/lib/useSimulation";
import { useUIStore } from "@/store/useUIStore";

export default function RunSimPage() {
  const params = useParams();
  const navigate = useNavigate();
  const showToast = useUIStore((s) => s.showToast);
  const agentId = params.agentId || "coder";
  const agent = REFERENCE_AGENTS[agentId] || REFERENCE_AGENTS.coder;

  const [picks, setPicks] = useState<StrategyPick[]>(() => default_picks(agent));
  const [speed, setSpeed] = useState(0.3);
  const sim = useSimulation(agent, picks, { speed });
  const streamRef = useRef<HTMLDivElement>(null);
  const pipelineRailRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (streamRef.current) streamRef.current.scrollTop = streamRef.current.scrollHeight;
  }, [sim.events.length]);

  useEffect(() => {
    setPicks(default_picks(agent));
    sim.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId]);

  // Cmd+Enter / Ctrl+Enter to run when idle
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !sim.running && !sim.done) {
        sim.start();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sim.running, sim.done, sim.start]);

  // Auto-scroll pipeline rail to keep active step centered
  useEffect(() => {
    const rail = pipelineRailRef.current;
    if (!rail) return;
    const active = rail.querySelector(".pipeline-step.running") as HTMLElement | null;
    if (!active) return;
    const railRect = rail.getBoundingClientRect();
    const stepRect = active.getBoundingClientRect();
    const stepCenter = stepRect.left + stepRect.width / 2 - railRect.left + rail.scrollLeft;
    rail.scrollTo({ left: Math.max(0, stepCenter - rail.clientWidth / 2), behavior: "smooth" });
  }, [sim.steps]);

  const baseline = sim.events.filter((e) => e.kind === "sample_evaluated") as Extract<StampedSimEvent, { kind: "sample_evaluated" }>[];
  const judgeVotes = sim.events.filter((e) => e.kind === "judge_vote") as Extract<StampedSimEvent, { kind: "judge_vote" }>[];
  const failureModes = sim.events.filter((e) => e.kind === "failure_mode") as Extract<StampedSimEvent, { kind: "failure_mode" }>[];
  const selectorChecks = sim.events.filter((e) => e.kind === "selector_check") as Extract<StampedSimEvent, { kind: "selector_check" }>[];
  const selectorReasoning = sim.events.find((e) => e.kind === "selector_reasoning") as Extract<StampedSimEvent, { kind: "selector_reasoning" }> | undefined;
  const strategiesPicked = sim.events.filter((e) => e.kind === "strategy_picked") as Extract<StampedSimEvent, { kind: "strategy_picked" }>[];
  const variantIters = sim.events.filter((e) => e.kind === "variant_iter") as Extract<StampedSimEvent, { kind: "variant_iter" }>[];
  const tournamentResults = sim.events.filter((e) => e.kind === "tournament_result") as Extract<StampedSimEvent, { kind: "tournament_result" }>[];
  const winner = sim.events.find((e) => e.kind === "winner") as Extract<StampedSimEvent, { kind: "winner" }> | undefined;
  const noImp = sim.events.find((e) => e.kind === "no_improvement") as Extract<StampedSimEvent, { kind: "no_improvement" }> | undefined;

  const baselineMean = baseline.length
    ? baseline.reduce((a, b) => a + b.score, 0) / baseline.length
    : null;

  type Variant = { name: string; target: string; history: number[]; status?: string };
  const variantsByStrat: Record<string, Variant> = {};
  for (const ev of variantIters) {
    if (!variantsByStrat[ev.strategy])
      variantsByStrat[ev.strategy] = { name: ev.strategy, target: ev.target, history: [] };
    variantsByStrat[ev.strategy].history.push(ev.score);
  }
  for (const ev of tournamentResults) {
    if (variantsByStrat[ev.strategy]) variantsByStrat[ev.strategy].status = ev.status;
  }

  let runningCost = 0;
  let runningCalls = 0;
  for (const ev of sim.events) {
    if (ev.kind === "sample_evaluated") { runningCost += 0.012; runningCalls += agent.arch_profile.avg_turns; }
    if (ev.kind === "judge_vote")       { runningCost += 0.008; runningCalls += JUDGE_PANEL.length; }
    if (ev.kind === "variant_iter")     { runningCost += 0.018; runningCalls += Math.round(agent.arch_profile.avg_turns * 1.5); }
    if (ev.kind === "selector_reasoning") { runningCost += 0.05; runningCalls += 1; }
  }

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "run sim", agent.name]} />

      <div className="agent-strip">
        <span className="as-label">agent</span>
        {Object.values(REFERENCE_AGENTS).map((a) => (
          <button
            key={a.id}
            className={`as-chip ${a.id === agentId ? "active" : ""}`}
            onClick={() => !sim.running && navigate(`/sim/${a.id}`)}
            disabled={sim.running}
            title={`${a.archetype} · ${a.arch_profile.num_blocks} block${a.arch_profile.num_blocks > 1 ? "s" : ""}${a.arch_profile.num_tools ? ` · ${a.arch_profile.num_tools} tools` : ""}`}
          >
            <span className="as-chip__glyph">
              {a.archetype === "solo" ? "○" : a.archetype === "multi-agent" ? "⊞" : "⌬"}
            </span>
            <span className="as-chip__name">{a.name}</span>
          </button>
        ))}
        <span className="as-meta">
          {agent.archetype} · {agent.arch_profile.num_blocks} block{agent.arch_profile.num_blocks > 1 ? "s" : ""}
          {agent.arch_profile.num_tools ? ` · ${agent.arch_profile.num_tools} tools` : ""}
        </span>
        <span style={{ flex: 1 }} />
        <span className="as-meta">speed</span>
        <select
          className="select-lab as-select"
          value={speed}
          onChange={(e) => setSpeed(+e.target.value)}
          disabled={sim.running}
        >
          <option value="0.3">3× fast</option>
          <option value="0.6">2×</option>
          <option value="1">1× realtime</option>
        </select>
        <div className="sim-controls">
          {!sim.running && !sim.done && (
            <button className="btn-primary lg" onClick={sim.start}>▶ RUN</button>
          )}
          {sim.running && (
            <button className="btn-ghost lg" onClick={sim.stop}>■ stop</button>
          )}
          {sim.done && (
            <button className="btn-ghost lg" onClick={sim.reset}>↻ reset</button>
          )}
        </div>
      </div>

      {(() => {
        const currentStep = PIPELINE_STEPS.find((s) => sim.steps[s.id] === "running");
        const bannerLabel = currentStep ? currentStep.label : sim.done ? "done" : "ready";
        const bannerMeta = currentStep ? currentStep.desc : sim.done ? "optimization complete" : "awaiting run";
        return (
          <div className="sim-stage-banner">
            <span className="sim-stage-banner__step">{bannerLabel}</span>
            <span className="sim-stage-banner__meta">{bannerMeta}</span>
          </div>
        );
      })()}

      <div className="pipeline-rail-wrap">
        <div className="pipeline-rail" ref={pipelineRailRef}>
          {PIPELINE_STEPS.map((s, i) => {
            const status = sim.steps[s.id];
            return (
              <div key={s.id} style={{ display: "contents" }}>
                <div className={`pipeline-step ${status || "pending"}`}>
                  <div className="num">{i + 1}</div>
                  <div className="lbl">
                    <div className="name">{s.label}</div>
                    <div className="desc">{s.desc}</div>
                  </div>
                  {status === "running" && <span className="spinner-dot" />}
                  {status === "done" && <span className="check">✓</span>}
                </div>
                {i < PIPELINE_STEPS.length - 1 && <div className={`pipeline-link ${status === "done" ? "done" : ""}`} />}
              </div>
            );
          })}
        </div>
        <div className="pipeline-fade-right" />
        <div className="pipeline-scroll-hint">→</div>
      </div>

      <div className="sim-bento">
        {/* Column 1 — agent context */}
        <div className="sim-bento-col">
          <SimPanel title="agent profile" kicker="introspect">
            <ArchProfileBlock agent={agent} />
          </SimPanel>

          <SimPanel
            title={`baseline · ${baseline.length}/5 samples`}
            kicker={baselineMean !== null ? `μ = ${baselineMean.toFixed(3)}` : "running…"}
          >
            {baseline.length === 0 && <EmptyHint text="awaiting baseline run" />}
            {baseline.map((ev, i) => (
              <BaselineSample key={i} ev={ev} />
            ))}
          </SimPanel>
        </div>

        {/* Column 2 — live feed + reasoning (event stream above diagnosis) */}
        <div className="sim-bento-col">
          <SimPanel title="event stream" kicker={`${sim.events.length} events`}>
            <div className="event-stream" ref={streamRef}>
              {sim.events.map((ev, i) => <EventRow key={i} ev={ev} />)}
              {sim.running && <div className="event-row live"><span className="dot" />live</div>}
              {sim.events.length === 0 && (
                <div className="empty-stream">
                  <div className="big-glyph">▶</div>
                  <div>press <span className="kbd-inline">run optimization</span> to start</div>
                  <div className="muted">9 steps · ~{Math.round(45 * speed)}s · cmd+enter to run</div>
                </div>
              )}
            </div>
          </SimPanel>

          {/* Diagnosis — single slot, branches between ghost (pre-run) and real */}
          <SimPanel
            title="diagnosis"
            kicker={failureModes.length > 0 ? agent.diagnosis.root_cause : "ghost preview · awaiting run"}
          >
            {failureModes.length > 0 ? (
              <>
                {failureModes.map((ev, i) => <FailureModeRow key={i} fm={ev.fm} />)}
                <div className="block-blame">
                  <div className="bb-label">block blame:</div>
                  {agent.diagnosis.block_blame.map((bb) => (
                    <div key={bb.block_id} className="bb-row">
                      <span className="bb-name">{bb.block_id}</span>
                      <div className="bb-bar"><div className="bb-fill" style={{ width: `${bb.rank_share * 100}%` }} /></div>
                      <span className="bb-pct">{(bb.rank_share * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="ghost-preview">
                {[1, 2].map((i) => (
                  <div key={i} className="ghost-fm-row">
                    <span className="ghost-fm-name">RF-?? failure mode</span>
                    <span className="ghost-fm-sev">—</span>
                  </div>
                ))}
                <div className="ghost-block-blame">
                  <div className="ghost-bb-label">block blame · pending</div>
                  {agent.blocks.map((b) => (
                    <div key={b} className="ghost-bb-row">
                      <span className="ghost-bb-name">{b}</span>
                      <div className="ghost-bb-bar"><div className="ghost-bb-fill" /></div>
                      <span className="ghost-bb-pct">—</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </SimPanel>

          {/* Meta-selector — single slot, branches ghost vs real */}
          <SimPanel
            title="★ meta-selector"
            kicker={selectorChecks.length > 0 ? `task props: ${[...infer_task_properties(agent)].join(", ") || "—"}` : "ghost · awaiting task analysis"}
          >
            {selectorChecks.length > 0 ? (
              <>
                {selectorChecks.map((ev, i) => (
                  <div key={i} className={`selector-row ${ev.allowed ? "ok" : "veto"}`}>
                    <span className="sym">{ev.allowed ? "✓" : "✗"}</span>
                    <span className="strat">{ev.strategy}</span>
                    <span className="reason">{ev.allowed ? "ok" : `vetoed · ${ev.tag}`}</span>
                  </div>
                ))}
                {selectorReasoning && (
                  <div className="selector-reasoning">
                    <div className="sr-eyebrow">selector reasoning</div>
                    <p>{selectorReasoning.text}</p>
                  </div>
                )}
                {strategiesPicked.length > 0 && (
                  <div className="picks-final">
                    {strategiesPicked.map((ev, i) => (
                      <div key={i} className="pick-card">
                        <div className="row">
                          <span className="glyph">{STRATEGY_CATALOG[ev.pick.strategy]?.glyph || "•"}</span>
                          <span className="name">{ev.pick.strategy}</span>
                          <span className="arrow">→</span>
                          <span className="target">{ev.pick.target}</span>
                        </div>
                        <div className="rationale">{ev.pick.rationale}</div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="ghost-preview">
                {["prompt-rewrite", "critic-insert", "self-consistency", "self-refine", "context-compress"].map((s) => (
                  <div key={s} className="ghost-selector-row">
                    <span className="ghost-sym">?</span>
                    <span className="ghost-strat">{s}</span>
                    <span className="ghost-reason">unevaluated</span>
                  </div>
                ))}
              </div>
            )}
          </SimPanel>
        </div>

        {/* Column 3 — judges, cost, results */}
        <div className="sim-bento-col">
          <SimPanel title="judge panel" kicker="JAF · 3 families">
            <div className="judge-list">
              {JUDGE_PANEL.map((j) => (
                <div key={j.id} className="judge-row">
                  <span className="judge-dot" style={{ background: j.color }} />
                  <span className="judge-name">{j.name}</span>
                  <span className="judge-family">{j.family}</span>
                </div>
              ))}
            </div>
            {judgeVotes.length > 0 && <JudgeVotesViz votes={judgeVotes} />}
          </SimPanel>

          <SimPanel title="cost meter" kicker={`$${runningCost.toFixed(3)} / $50.000`}>
            <div className="cost-bar">
              <div className="cost-fill" style={{ width: `${Math.min(100, (runningCost / 50) * 100)}%` }} />
            </div>
            <div className="cost-stats">
              <div><span className="lbl">calls</span><span className="v">{runningCalls}</span></div>
              <div><span className="lbl">cost</span><span className="v">${runningCost.toFixed(3)}</span></div>
              <div><span className="lbl">budget</span><span className="v">$50.000</span></div>
            </div>
          </SimPanel>

          {Object.keys(variantsByStrat).length > 0 ? (
            <SimPanel title="variant tournament" kicker={`${Object.keys(variantsByStrat).length} variants`}>
              {Object.values(variantsByStrat).map((v) => (
                <VariantRow key={v.name} v={v} baseline={agent.baseline_score} />
              ))}
            </SimPanel>
          ) : (
            !sim.running && !sim.done && (
              <SimPanel title="variant tournament" kicker="ghost · 3 slots">
                <div className="ghost-preview">
                  {[1, 2, 3].map((n) => (
                    <div key={n} className="ghost-variant-row">
                      <span className="ghost-variant-name">v{n}</span>
                      <span className="ghost-variant-strat">strategy → target</span>
                      <span className="ghost-variant-score">score —</span>
                      <span className="ghost-variant-delta">δ —</span>
                    </div>
                  ))}
                </div>
              </SimPanel>
            )
          )}

          {(winner || noImp) && (
            <div className={`winner-card ${winner ? "win" : "noimp"}`}>
              {winner ? (
                <>
                  <div className="wc-eyebrow">★ winner</div>
                  <div className="wc-strategy">{winner.strategy}</div>
                  <div className="wc-target">→ {winner.target}</div>
                  <div className="wc-scores">
                    <div><span className="l">baseline</span><span className="v">{agent.baseline_score.toFixed(3)}</span></div>
                    <div className="arrow">→</div>
                    <div><span className="l">final</span><span className="v hi">{winner.final_score.toFixed(3)}</span></div>
                    <div className="delta">+{winner.delta.toFixed(3)}</div>
                  </div>
                  <div className="wc-foot">{winner.total_calls} calls · ${winner.total_cost.toFixed(3)}</div>
                  <button
                    className="btn-primary"
                    style={{ marginTop: 12 }}
                    onClick={() => showToast(`exported ${agent.name}-improved.py`, "success")}
                  >↓ export improved agent</button>
                </>
              ) : noImp ? (
                <>
                  <div className="wc-eyebrow">no improvement</div>
                  <div className="wc-strategy" style={{ fontSize: 18 }}>all variants regressed or stalled</div>
                  <div className="wc-foot">{noImp.total_calls} calls · ${noImp.total_cost.toFixed(3)}</div>
                </>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}

// helpers ─────────────────────────────────────────────────────────────

function SimPanel({
  title,
  kicker,
  children,
  fill,
  defaultOpen = true,
}: {
  title: string;
  kicker?: string;
  children: React.ReactNode;
  fill?: boolean;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className={`sim-panel${fill ? " fill" : ""}${open ? "" : " collapsed"}`}>
      <button
        type="button"
        className="sim-panel-head"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <span className={`sim-panel-chevron ${open ? "open" : "closed"}`} aria-hidden>▸</span>
        <span className="sim-panel-title">{title}</span>
        {kicker && <span className="sim-panel-kicker">{kicker}</span>}
      </button>
      {open && <div className="sim-panel-body">{children}</div>}
    </section>
  );
}

function EmptyHint({ text }: { text: string }) {
  return <div className="sim-empty">{text}</div>;
}

function ArchProfileBlock({ agent }: { agent: DemoReferenceAgent }) {
  const p = agent.arch_profile;
  return (
    <div className="arch-grid">
      <div><span className="k">archetype</span><span className="v">{p.archetype}</span></div>
      <div><span className="k">blocks</span><span className="v">{agent.blocks.join(" → ")}</span></div>
      <div><span className="k">tools</span><span className="v">{p.num_tools}</span></div>
      <div><span className="k">avg turns</span><span className="v">{p.avg_turns}</span></div>
      <div><span className="k">avg tokens</span><span className="v">{p.avg_tokens_per_run.toLocaleString()}</span></div>
      <div><span className="k">retrieval</span><span className="v">{p.uses_retrieval ? "yes" : "no"}</span></div>
      <div className="full"><span className="k">task</span><span className="v">{agent.task_description}</span></div>
    </div>
  );
}

function BaselineSample({ ev }: { ev: Extract<StampedSimEvent, { kind: "sample_evaluated" }> }) {
  const cls = ev.score >= 0.6 ? "hi" : ev.score >= 0.4 ? "mid" : "lo";
  return (
    <div className="bl-sample">
      <div className="bl-head">
        <span className="bl-idx">#{ev.idx + 1}</span>
        <span className={`bl-score ${cls}`}>{ev.score.toFixed(3)}</span>
      </div>
      <div className="bl-input">{ev.input}</div>
      <div className="bl-output">{ev.output}</div>
    </div>
  );
}

function FailureModeRow({ fm }: { fm: { component: string; symptom: string; severity: "low" | "medium" | "high" } }) {
  return (
    <div className={`fm-row sev-${fm.severity}`}>
      <span className="fm-comp">{fm.component}</span>
      <span className="fm-symp">{fm.symptom}</span>
      <span className={`fm-sev sev-${fm.severity}`}>{fm.severity}</span>
    </div>
  );
}

function VariantRow({ v, baseline }: { v: { name: string; target: string; history: number[]; status?: string }; baseline: number }) {
  const last = v.history[v.history.length - 1] ?? baseline;
  const delta = last - baseline;
  const stroke =
    v.status === "accepted" ? "var(--color-mint)" :
    v.status === "rejected" ? "var(--color-status-rejected)" : "var(--color-accent)";
  return (
    <div className={`variant-row v-${v.status || "running"}`}>
      <div className="v-head">
        <span className="v-glyph">{STRATEGY_CATALOG[v.name]?.glyph || "•"}</span>
        <span className="v-name">{v.name}</span>
        <span className="v-target">→ {v.target}</span>
        <span className={`v-status ${v.status || "running"}`}>{v.status || "running"}</span>
      </div>
      <div className="v-track">
        <Sparkline values={[baseline, ...v.history]} w={220} h={28} stroke={stroke} />
      </div>
      <div className="v-foot">
        <span>iter {v.history.length}</span>
        <span className="v-score">{last.toFixed(3)}</span>
        <span className={delta >= 0 ? "delta-pos" : "delta-neg"}>
          {delta >= 0 ? "+" : ""}{delta.toFixed(3)}
        </span>
      </div>
    </div>
  );
}

function JudgeVotesViz({ votes }: { votes: Extract<StampedSimEvent, { kind: "judge_vote" }>[] }) {
  return (
    <div className="judge-votes">
      <div className="jv-head">recent samples</div>
      {votes.slice(-3).map((ev, i) => (
        <div key={i} className="jv-row">
          <span className="jv-idx">s{ev.sampleIdx + 1}</span>
          <div className="jv-bars">
            {ev.votes.map((v) => {
              const j = JUDGE_PANEL.find((j) => j.id === v.judge)!;
              return (
                <div key={v.judge} className="jv-bar" title={`${j.name}: ${v.score.toFixed(3)}`}>
                  <div className="jv-fill" style={{ height: `${v.score * 100}%`, background: j.color }} />
                </div>
              );
            })}
          </div>
          <span className="jv-mean">{(ev.votes.reduce((a, b) => a + b.score, 0) / ev.votes.length).toFixed(2)}</span>
        </div>
      ))}
    </div>
  );
}

function EventRow({ ev }: { ev: StampedSimEvent }) {
  const t = new Date(ev.ts);
  const ts = `${String(t.getMinutes()).padStart(2, "0")}:${String(t.getSeconds()).padStart(2, "0")}`;
  let body: React.ReactNode = null;
  let kind = "info";

  switch (ev.kind) {
    case "pipeline_step":
      body = <><span className="ev-kind">step.{ev.step}</span> {ev.status}</>;
      kind = ev.status === "done" ? "ok" : "info";
      break;
    case "log":
      body = <span>{ev.text}</span>;
      kind = "muted";
      break;
    case "sample_evaluated":
      body = <><span className="ev-kind">baseline</span> sample #{ev.idx + 1} · score={ev.score.toFixed(3)}</>;
      break;
    case "rubric_criterion":
      body = <><span className="ev-kind">rubric</span> {ev.criterion.name} · w={ev.criterion.weight}</>;
      break;
    case "judge_vote": {
      const span = Math.max(...ev.votes.map((v) => v.score)) - Math.min(...ev.votes.map((v) => v.score));
      body = <><span className="ev-kind">judges</span> sample {ev.sampleIdx + 1} · {ev.votes.map((v) => `${v.judge}=${v.score.toFixed(2)}`).join(" ")} {span > 0.2 ? "· split" : ""}</>;
      kind = span > 0.2 ? "warn" : "info";
      break;
    }
    case "failure_mode":
      body = <><span className="ev-kind">diagnose</span> {ev.fm.component} · {ev.fm.symptom} ({ev.fm.severity})</>;
      kind = ev.fm.severity === "high" ? "err" : ev.fm.severity === "medium" ? "warn" : "info";
      break;
    case "selector_check":
      body = <><span className="ev-kind">select</span> {ev.strategy} · {ev.allowed ? "ok" : `VETO · ${ev.tag}`}</>;
      kind = ev.allowed ? "ok" : "warn";
      break;
    case "selector_reasoning":
      body = <><span className="ev-kind">select.reason</span> {ev.text.slice(0, 80)}…</>;
      break;
    case "strategy_picked":
      body = <><span className="ev-kind">pick</span> {ev.pick.strategy} → {ev.pick.target}</>;
      kind = "ok";
      break;
    case "strategy_start":
      body = <><span className="ev-kind">execute.start</span> {ev.pick.strategy} → {ev.pick.target}</>;
      break;
    case "variant_iter":
      body = <><span className="ev-kind">variant</span> {ev.strategy} iter {ev.iter} · score={ev.score.toFixed(3)}</>;
      kind = ev.score > ev.prev ? "ok" : "muted";
      break;
    case "variant_accepted":
      body = <><span className="ev-kind">accepted</span> {ev.strategy} · final={ev.score.toFixed(3)} · Δ=+{ev.delta.toFixed(3)}</>;
      kind = "ok";
      break;
    case "variant_rejected":
      body = <><span className="ev-kind">rejected</span> {ev.strategy} · final={ev.score.toFixed(3)} · {ev.reason}</>;
      kind = "err";
      break;
    case "tournament_result":
      body = <><span className="ev-kind">tournament</span> {ev.strategy} · {ev.status}</>;
      kind = ev.status === "accepted" ? "ok" : "muted";
      break;
    case "winner":
      body = <><span className="ev-kind">★ winner</span> {ev.strategy} · {ev.final_score.toFixed(3)} (Δ=+{ev.delta.toFixed(3)})</>;
      kind = "ok";
      break;
    case "no_improvement":
      body = <><span className="ev-kind">done</span> no improvement found</>;
      kind = "warn";
      break;
  }

  return (
    <div className={`event-row k-${kind}`}>
      <span className="ev-ts">{ts}</span>
      <span className="ev-body">{body}</span>
    </div>
  );
}
