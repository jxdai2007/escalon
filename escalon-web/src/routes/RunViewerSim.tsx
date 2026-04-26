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
const REPLAY_HISTORY_MS = 600;   // fast catch-up while replaying history
const REPLAY_LIVE_MS = 4_000;    // realistic live cadence afterwards

export default function RunViewerSim() {
  const [runKey, setRunKey] = useState(0);
  const [events, setEvents] = useState<LoopEvent[]>([]);
  const queueRef = useRef<LoopEvent[]>([]);
  const historyLeftRef = useRef(0);

  useEffect(() => {
    setEvents([]);
    queueRef.current = [
      ...MOCK_EVENT_HISTORY.map((e) => ({ ...e })),
      ...MOCK_EVENT_FUTURE.map((e) => ({ ...e, ts: new Date().toISOString() }) as LoopEvent),
    ];
    historyLeftRef.current = MOCK_EVENT_HISTORY.length;

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    function tick() {
      if (cancelled) return;
      const next = queueRef.current.shift();
      if (!next) {
        // Loop: requeue future segment so the sim never goes silent
        queueRef.current = MOCK_EVENT_FUTURE.map((e) => ({
          ...e,
          sequence_id: e.sequence_id + 100,
          ts: new Date().toISOString(),
        }) as LoopEvent);
      } else {
        setEvents((es) => [...es, { ...next, ts: new Date().toISOString() }]);
        if (historyLeftRef.current > 0) historyLeftRef.current -= 1;
      }
      const delay = historyLeftRef.current > 0 ? REPLAY_HISTORY_MS : REPLAY_LIVE_MS;
      timer = setTimeout(tick, delay);
    }
    timer = setTimeout(tick, REPLAY_HISTORY_MS);

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [runKey]);

  const restart = () => setRunKey((k) => k + 1);

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", SIM_BAKEOFF_ID]} />
      <div className="run-shell">
        <header className="run-top-bar">
          <span className="status-pill status-pill-live">loop_running</span>
          <span className="run-id">{SIM_BAKEOFF_ID}</span>
          <span className="run-top-bar-actions">
            <span style={{
              fontSize: 11,
              color: "var(--color-text-faint)",
              fontFamily: "var(--font-mono)",
              letterSpacing: "0.08em",
              marginRight: 12,
            }}>
              ◉ sim
            </span>
            <button
              type="button"
              className="btn-ghost"
              onClick={restart}
              title="replay the simulation from the beginning"
            >
              ↺ restart
            </button>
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
