// Design-iteration sandbox for the /runs/:id (loop viewer) screen.
// Composes redesigned components with sim-driven mock events.
// Route: /runs/sim/loop

import { useState, useEffect, useRef } from "react";
import AppHeader from "@/components/AppHeader";
import { MetricsBoard } from "@/components/viewer/MetricsBoard";
import { PipelineProgress } from "@/components/viewer/PipelineProgress";
import { LineageTreeLive } from "@/components/viewer/LineageTreeLive";
import { EventTicker } from "@/components/viewer/EventTicker";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import {
  MOCK_EVENT_HISTORY,
  MOCK_EVENT_FUTURE,
  MOCK_LINEAGE_EXTENDED,
  MOCK_LINEAGE_LABELS,
  MOCK_META_PERIODS,
  MOCK_METRICS,
  MOCK_LOOP_ENTRY,
} from "@/lib/sim-data";
import type { LoopEvent, LoopMetrics, LoopListEntry } from "@/lib/types";

const SIM_LOOP_ID = "sim-loop-coder";
const SIM_BAKEOFF_ID = "sim-bakeoff-coder";
const EVENT_INTERVAL_MS = 4_000;

export default function RunViewerSim() {
  const [events, setEvents] = useState<LoopEvent[]>(() =>
    MOCK_EVENT_HISTORY.map((e) => ({ ...e })),
  );
  const futureRef = useRef([...MOCK_EVENT_FUTURE]);

  useEffect(() => {
    const id = setInterval(() => {
      const next = futureRef.current.shift();
      if (!next) {
        futureRef.current = MOCK_EVENT_FUTURE.map((e) => ({
          ...e,
          sequence_id: e.sequence_id + 100,
        }));
        return;
      }
      setEvents((es) => [...es, { ...next, ts: new Date().toISOString() }]);
    }, EVENT_INTERVAL_MS);
    return () => clearInterval(id);
  }, []);

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", SIM_BAKEOFF_ID]} />
      <div className="run-shell">
        <header className="run-top-bar">
          <span className="status-pill">loop_running</span>
          <span className="run-id">{SIM_BAKEOFF_ID}</span>
          <span className="muted">loop: {SIM_LOOP_ID}</span>
          <span style={{
            marginLeft: "auto",
            fontSize: 11,
            color: "var(--color-text-faint)",
            fontFamily: "var(--font-mono)",
            letterSpacing: "0.08em",
          }}>
            ◉ sim
          </span>
        </header>

        <div className="run-body">
          <div className="loop-running-canvas">
            <MetricsBoard
              loopId={SIM_LOOP_ID}
              baselineScore={0.55}
              costCap={20}
              sparkline={[0.55, 0.62, 0.67, 0.71, 0.73, 0.73]}
              simData={{
                metrics: MOCK_METRICS as LoopMetrics,
                loopEntry: MOCK_LOOP_ENTRY as LoopListEntry,
              }}
            />
            <PipelineProgress events={events} />
            <LineageTreeLive
              nodes={MOCK_LINEAGE_EXTENDED}
              meta={MOCK_META_PERIODS}
              labels={MOCK_LINEAGE_LABELS}
              initialSelected="U3"
            />
          </div>
          <aside className="run-rail">
            <EventTicker events={events} live />
            <ResearchNotesRail events={events} live />
          </aside>
        </div>
      </div>
    </main>
  );
}
