import { useEffect, useMemo, useRef } from "react";
import type { LoopEvent } from "@/lib/types";
import type { Phase } from "@/lib/runs-phase";
import { PIPELINE_STEPS } from "@/lib/escalon-data";

interface Props {
  phase: Phase;
  events: LoopEvent[];
}

type StepStatus = "pending" | "running" | "done";

const KIND_TO_STEP: Record<string, string> = {
  // introspect
  archetype_detected: "introspect",
  // baseline
  baseline_scored: "baseline",
  // rubric
  rubric_generated: "rubric",
  // score
  score_computed: "score",
  // diagnose
  diagnosis_done: "diagnose",
  // select
  strategy_picked: "select",
  strategy_proposed: "select",
  // execute
  variant_built: "execute",
  variant_scored: "execute",
  variant_accepted: "execute",
  // compare
  layer_advanced: "compare",
  // return
  run_complete: "return",
};

function stepStatusFromEvents(events: LoopEvent[]): Record<string, StepStatus> {
  const status: Record<string, StepStatus> = {};
  for (const step of PIPELINE_STEPS) status[step.id] = "pending";
  for (const ev of events) {
    const stepId = KIND_TO_STEP[ev.kind];
    if (stepId && status[stepId] !== undefined) status[stepId] = "done";
  }
  // Mark first non-done step as running if we have any events
  for (const step of PIPELINE_STEPS) {
    if (status[step.id] === "pending") {
      status[step.id] = events.length > 0 ? "running" : "pending";
      break;
    }
  }
  return status;
}

export function LiveCanvas({ phase, events }: Props) {
  const streamRef = useRef<HTMLDivElement>(null);
  const pipelineRailRef = useRef<HTMLDivElement>(null);
  const stepStatus = useMemo(() => stepStatusFromEvents(events), [events]);
  const running = phase === "loop_running";

  useEffect(() => {
    if (streamRef.current) {
      streamRef.current.scrollTop = streamRef.current.scrollHeight;
    }
  }, [events.length]);

  const currentStep = PIPELINE_STEPS.find((s) => stepStatus[s.id] === "running");
  const bannerLabel =
    currentStep?.label ??
    (events.length === 0 ? "waiting for first event" : "complete");
  const bannerMeta = `${events.length} events`;

  return (
    <div className="run-live-canvas">
      <div className="sim-stage-banner">
        <span className="sim-stage-banner__step">{bannerLabel}</span>
        <span className="sim-stage-banner__meta">{bannerMeta}</span>
      </div>

      <div className="pipeline-rail-wrap">
        <div className="pipeline-rail" ref={pipelineRailRef}>
          {PIPELINE_STEPS.map((s, i) => {
            const status = stepStatus[s.id];
            return (
              <div key={s.id} className="pipeline-step-wrap" style={{ display: "flex", alignItems: "center" }}>
                <div className={`pipeline-step ${status}`}>
                  <div className="num">{i + 1}</div>
                  <div className="lbl">
                    <div className="name">{s.label}</div>
                    <div className="desc">{s.desc}</div>
                  </div>
                  {status === "running" && <span className="spinner-dot" />}
                  {status === "done" && <span className="check">✓</span>}
                </div>
                {i < PIPELINE_STEPS.length - 1 && (
                  <div className={`pipeline-link ${status === "done" ? "done" : ""}`} />
                )}
              </div>
            );
          })}
        </div>
        <div className="pipeline-fade-right" />
      </div>

      <div className="sim-bento">
        <div className="sim-bento-col" />
        <div className="sim-bento-col">
          <div className="event-stream" ref={streamRef} style={{ maxHeight: "420px", overflowY: "auto" }}>
            {running && (
              <div className="event-row live">
                <span className="dot" />
                live
              </div>
            )}
            {events.length === 0 && (
              <div className="empty-stream">
                <div className="big-glyph">&#9654;</div>
                <div>warming up — first event will appear here</div>
              </div>
            )}
            {events.slice(-200).map((e) => (
              <div key={e.sequence_id} className="event-row">
                <span className="ev-ts">{e.ts.slice(11, 19)}</span>
                <span className="ev-kind">{e.kind}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
