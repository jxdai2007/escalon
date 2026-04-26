import { useEffect, useMemo, useRef } from "react";
import type { LoopEvent } from "@/lib/types";
import { STEP_META } from "@/lib/escalon-data";

export type ChipState = "running" | "done";
export interface RailChip {
  groupKey: string;       // "setup" | `iter:${n}` | "return"
  stepId: string;
  state: ChipState;
}

const SETUP_STEPS: ReadonlyArray<string> = ["introspect", "baseline", "rubric", "score"];
const ITER_STEPS: ReadonlyArray<string> = ["diagnose", "select", "execute", "compare", "score"];

interface DeriveOpts {
  halted: boolean;
  iters?: number;
}

export function chipsFromEvents(rawEvents: LoopEvent[], opts: DeriveOpts): RailChip[] {
  // Frozen past-run synthesis: when we're halted (phase === "loop_done") and have
  // no replayable events, reconstruct a fully-completed rail so the viewer shows
  // the historical pipeline (introspect → ... → return) instead of a single chip.
  if (opts.halted && rawEvents.length === 0) {
    const synthesized: RailChip[] = [];
    for (const stepId of SETUP_STEPS) {
      synthesized.push({ groupKey: "setup", stepId, state: "done" });
    }
    const iterCount = Math.max(0, Math.floor(opts.iters ?? 0));
    for (let n = 1; n <= iterCount; n++) {
      for (const stepId of ITER_STEPS) {
        synthesized.push({ groupKey: `iter:${n}`, stepId, state: "done" });
      }
    }
    synthesized.push({ groupKey: "return", stepId: "return", state: "done" });
    return synthesized;
  }

  const events = [...rawEvents].sort((a, b) => a.sequence_id - b.sequence_id);

  const setupDone: Record<string, boolean> = {
    introspect: false, baseline: false, rubric: false, score: false,
  };

  type IterState = { n: number; done: Record<string, boolean>; runningStep: string | null };
  const iters: IterState[] = [];

  let setupClosed = false;

  for (const e of events) {
    switch (e.kind) {
      case "baseline_scored":
        setupDone.introspect = true;
        setupDone.baseline = true;
        setupDone.score = true;
        break;
      case "rubric_evolved":
      case "rubric_evolution_failed":
      case "rubric_evolution_pending":
      case "rubric_evolution_rejected":
        setupDone.rubric = true;
        break;
      case "iteration_start": {
        setupClosed = true;
        const n = (e.data?.iter_n as number) ?? iters.length + 1;
        iters.push({
          n,
          done: { diagnose: false, select: false, execute: false, compare: false, score: false },
          runningStep: "diagnose",
        });
        break;
      }
      case "diagnosis_done": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.diagnose = true;
        cur.runningStep = "select";
        break;
      }
      case "strategy_picked": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.select = true;
        cur.runningStep = "execute";
        break;
      }
      case "discovery_started":
      case "discovery_finding":
      case "discovery_completed":
      case "strategy_proposed": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        if (!cur.done.select) cur.runningStep = "select";
        break;
      }
      case "variant_built":
      case "variant_build_failed":
        break;
      case "variant_scored": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.execute = true;
        cur.runningStep = "compare";
        break;
      }
      case "variant_accepted":
      case "variant_rejected": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.compare = true;
        cur.runningStep = "score";
        break;
      }
      case "layer_advanced": {
        const cur = iters[iters.length - 1];
        if (!cur) break;
        cur.done.score = true;
        cur.runningStep = null;
        break;
      }
      default:
        break;
    }
  }

  const chips: RailChip[] = [];

  for (const stepId of SETUP_STEPS) {
    if (setupDone[stepId]) {
      chips.push({ groupKey: "setup", stepId, state: "done" });
    } else if (!setupClosed && stepId === "introspect" && events.length === 0) {
      chips.push({ groupKey: "setup", stepId, state: "running" });
    }
  }

  for (const iter of iters) {
    for (const stepId of ITER_STEPS) {
      if (iter.done[stepId]) {
        chips.push({ groupKey: `iter:${iter.n}`, stepId, state: "done" });
      } else if (iter.runningStep === stepId) {
        chips.push({ groupKey: `iter:${iter.n}`, stepId, state: "running" });
      }
    }
  }

  if (opts.halted) {
    chips.push({ groupKey: "return", stepId: "return", state: "done" });
  }

  return chips;
}

interface Props {
  events: LoopEvent[];
  halted?: boolean;
  /**
   * Iteration count for frozen past runs (loop.iters). When `halted` is true
   * and `events` is empty, the rail is synthesized from this value so the
   * historical pipeline renders instead of a lone "introspect" chip.
   */
  iters?: number;
}

export function PipelineProgress({ events, halted = false, iters }: Props) {
  const chips = useMemo(
    () => chipsFromEvents(events, { halted, iters }),
    [events, halted, iters],
  );
  const doneCount = chips.filter((c) => c.state === "done").length;
  const runningStep = chips.find((c) => c.state === "running");
  const fillPct = chips.length > 1 ? (doneCount / Math.max(1, chips.length - 1)) * 100 : 0;

  const scrollerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scrollerRef.current;
    if (!el) return;
    el.scrollTo({ left: el.scrollWidth, behavior: "smooth" });
  }, [chips.length]);

  type Group = { key: string; tag: string | null; chips: RailChip[] };
  const groups: Group[] = [];
  for (const c of chips) {
    if (groups.length === 0 || groups[groups.length - 1].key !== c.groupKey) {
      const tag = c.groupKey === "setup" ? "setup"
        : c.groupKey === "return" ? null
        : c.groupKey.replace("iter:", "iter ");
      groups.push({ key: c.groupKey, tag, chips: [c] });
    } else {
      groups[groups.length - 1].chips.push(c);
    }
  }

  return (
    <div className="lvr-pipeline">
      <div className="lvr-pipeline-stream-scroller" ref={scrollerRef}>
        <div className="lvr-pipeline-inner">
          <div className="lvr-pipeline-track-bg" />
          <div
            className="lvr-pipeline-track-fill"
            style={{ width: `${fillPct}%` }}
          />
          <div className="lvr-pipeline-stream">
            {groups.map((g, gi) => (
              <div key={g.key} className="lvr-pipeline-group">
                {g.tag && <span className="lvr-pipeline-iter-tag">{g.tag}</span>}
                {gi > 0 && <div className="lvr-pipeline-divider" aria-hidden />}
                <div className="lvr-pipeline-group-chips">
                  {g.chips.map((c, i) => (
                    <div key={`${g.key}:${c.stepId}:${i}`} className={`lvr-pipeline-step ${c.state}`}>
                      <div className="lvr-pipeline-marker">
                        {c.state === "done" ? "✓" : "•"}
                      </div>
                      <div className="lvr-pipeline-label">
                        {STEP_META[c.stepId]?.label ?? c.stepId}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      {runningStep && (
        <div className="lvr-pipeline-active">
          <div className="lvr-pipeline-active-lbl">in flight</div>
          <div className="lvr-pipeline-active-name">
            {STEP_META[runningStep.stepId]?.label ?? runningStep.stepId}
          </div>
          <div className="lvr-pipeline-active-desc">
            {STEP_META[runningStep.stepId]?.desc ?? ""}
          </div>
        </div>
      )}
    </div>
  );
}
