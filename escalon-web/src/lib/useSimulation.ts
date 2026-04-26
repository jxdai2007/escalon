// React hook wrapping the sim-engine generator.

import { useCallback, useEffect, useRef, useState } from "react";
import {
  runPipeline,
  type SimController,
  type StampedSimEvent,
  type StrategyPick,
} from "@/lib/sim-engine";
import type { DemoReferenceAgent } from "@/lib/escalon-data";

export interface UseSimulationOpts {
  speed?: number;
}

export function useSimulation(
  agent: DemoReferenceAgent,
  picks: StrategyPick[],
  opts: UseSimulationOpts = {},
) {
  const speed = opts.speed ?? 1;
  const [running, setRunning] = useState(false);
  const [done, setDone] = useState(false);
  const [events, setEvents] = useState<StampedSimEvent[]>([]);
  const [steps, setSteps] = useState<Record<string, "running" | "done">>({});
  const controllerRef = useRef<SimController>({ cancelled: false, speed });
  const runId = useRef(0);

  const start = useCallback(() => {
    if (running) return;
    setRunning(true);
    setDone(false);
    setEvents([]);
    setSteps({});
    runId.current++;
    const myRun = runId.current;
    const controller: SimController = { cancelled: false, speed };
    controllerRef.current = controller;
    (async () => {
      const gen = runPipeline(agent, picks, controller);
      for await (const ev of gen) {
        if (myRun !== runId.current) return;
        const stamped: StampedSimEvent = { ...ev, ts: Date.now() };
        setEvents((es) => [...es, stamped]);
        if (ev.kind === "pipeline_step") {
          setSteps((s) => ({ ...s, [ev.step]: ev.status }));
        }
      }
      if (myRun === runId.current) {
        setRunning(false);
        setDone(true);
      }
    })();
  }, [agent, picks, running, speed]);

  const stop = useCallback(() => {
    controllerRef.current.cancelled = true;
    setRunning(false);
  }, []);

  const reset = useCallback(() => {
    controllerRef.current.cancelled = true;
    runId.current++;
    setRunning(false);
    setDone(false);
    setEvents([]);
    setSteps({});
  }, []);

  useEffect(() => () => { controllerRef.current.cancelled = true; }, []);

  return { running, done, events, steps, start, stop, reset };
}
