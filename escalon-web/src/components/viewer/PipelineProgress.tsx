import { useMemo } from "react";
import type { LoopEvent } from "@/lib/types";
import { PIPELINE_STEPS } from "@/lib/escalon-data";

interface Props {
  events: LoopEvent[];
}

const KIND_TO_STEP: Record<string, string> = {
  archetype_detected: "introspect",
  baseline_scored: "baseline",
  rubric_generated: "rubric",
  score_computed: "score",
  diagnosis_done: "diagnose",
  strategy_picked: "select",
  strategy_proposed: "select",
  variant_built: "execute",
  variant_scored: "execute",
  variant_accepted: "execute",
  layer_advanced: "compare",
  run_complete: "return",
};

type Status = "pending" | "running" | "done";

function computeStatus(events: LoopEvent[]): Record<string, Status> {
  const status: Record<string, Status> = {};
  for (const s of PIPELINE_STEPS) status[s.id] = "pending";
  for (const e of events) {
    const step = KIND_TO_STEP[e.kind];
    if (step && status[step] !== undefined) status[step] = "done";
  }
  for (const s of PIPELINE_STEPS) {
    if (status[s.id] === "pending") {
      status[s.id] = events.length > 0 ? "running" : "pending";
      break;
    }
  }
  return status;
}

export function PipelineProgress({ events }: Props) {
  const status = useMemo(() => computeStatus(events), [events]);
  const runningStep = PIPELINE_STEPS.find((s) => status[s.id] === "running");
  const stepCount = PIPELINE_STEPS.length;
  const doneCount = PIPELINE_STEPS.filter((s) => status[s.id] === "done").length;

  return (
    <div className="lvr-pipeline">
      <div className="lvr-pipeline-inner">
        <div className="lvr-pipeline-track-bg" />
        <div
          className="lvr-pipeline-track-fill"
          style={{ width: `calc((100% - (100% / ${stepCount})) * ${doneCount} / ${stepCount - 1})` }}
        />
        <div
          className="lvr-pipeline-grid"
          style={{ gridTemplateColumns: `repeat(${stepCount}, 1fr)` }}
        >
          {PIPELINE_STEPS.map((s, i) => {
            const st = status[s.id];
            return (
              <div key={s.id} className={`lvr-pipeline-step ${st}`}>
                <div className="lvr-pipeline-marker">{st === "done" ? "✓" : i + 1}</div>
                <div className="lvr-pipeline-label">{s.label}</div>
              </div>
            );
          })}
        </div>
      </div>
      {runningStep && (
        <div className="lvr-pipeline-active">
          <div className="lvr-pipeline-active-lbl">
            step {PIPELINE_STEPS.findIndex((s) => s.id === runningStep.id) + 1} of {stepCount} · in flight
          </div>
          <div className="lvr-pipeline-active-name">{runningStep.label}</div>
          <div className="lvr-pipeline-active-desc">{runningStep.desc}</div>
        </div>
      )}
    </div>
  );
}
