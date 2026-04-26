import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Matrix } from "@/components/viewer/Matrix";
import { LiveCanvas } from "@/components/viewer/LiveCanvas";
import { LineageTree } from "@/components/viewer/LineageTree";
import { RubricRail } from "@/components/viewer/RubricRail";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { NodeDetailPanel } from "@/components/NodeDetailPanel";
import { MetricsBanner } from "@/components/viewer/MetricsBanner";
import { ExportPanel } from "@/components/ExportPanel";
import { useRun } from "@/lib/run-entity";
import { api } from "@/lib/api";
import type { LoopEvent } from "@/lib/types";

export default function RunViewer() {
  const params = useParams();
  const bakeoffId = params.id ?? "";
  const run = useRun(bakeoffId);

  // Loop event stream — only active when phase 2 is running and we have a loop_id
  const events = useQuery({
    queryKey: ["loop-events", run.loop_id],
    queryFn: () => (run.loop_id ? api.listEvents(run.loop_id) : Promise.resolve({ events: [] as LoopEvent[] })),
    enabled: !!run.loop_id,
    refetchInterval: run.phase === "loop_running" ? 5_000 : false,
  });

  if (run.isLoading) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", bakeoffId]} />
        <div className="real-page"><p className="muted">loading…</p></div>
      </main>
    );
  }

  if (run.error || !run.bakeoff) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", bakeoffId]} />
        <div className="real-page"><p className="error">run not found</p></div>
      </main>
    );
  }

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", run.bakeoff.id]} />
      <div className="run-shell">
        <RunTopBar run={run} />
        <div className="run-body">
          <RunMain run={run} events={events.data?.events ?? []} />
          <RunRail run={run} events={events.data?.events ?? []} />
        </div>
      </div>
    </main>
  );
}

function RunTopBar({ run }: { run: ReturnType<typeof useRun> }) {
  return (
    <header className="run-top-bar">
      <span className="status-pill">{run.phase}</span>
      <span className="run-id">{run.bakeoff_id}</span>
      {run.loop_id && <span className="muted">loop: {run.loop_id}</span>}
    </header>
  );
}

function RunMain({ run, events }: { run: ReturnType<typeof useRun>; events: LoopEvent[] }) {
  const [selected, setSelected] = useState<string | null>(null);

  const nodeDetailQ = useQuery({
    queryKey: ["loop", run.loop_id, "node", selected],
    queryFn: () => api.getNode(run.loop_id!, selected!),
    enabled: !!run.loop_id && !!selected,
  });

  if (run.phase === "bakeoff_running") {
    return <Matrix bakeoffId={run.bakeoff_id} />;
  }
  if (run.phase === "bakeoff_done") {
    return <BakeoffDoneCanvas run={run} />;
  }
  if (run.phase === "loop_running") {
    return (
      <div className="loop-running-canvas">
        {run.loop_id && <MetricsBanner loopId={run.loop_id} />}
        <LiveCanvas phase={run.phase} events={events} />
        {run.loop_id && (
          <LineageTree
            loopId={run.loop_id}
            currentNodeId={selected}
            onNodeClick={setSelected}
          />
        )}
      </div>
    );
  }
  if (run.phase === "loop_done") {
    if (!run.loop_id) return <p className="muted">loop not present</p>;
    return (
      <div className="loop-done">
        <MetricsBanner loopId={run.loop_id} />
        <ExportPanel loopId={run.loop_id} />
        <LineageTree
          loopId={run.loop_id}
          currentNodeId={selected}
          onNodeClick={setSelected}
        />
        {selected && nodeDetailQ.data && (
          <NodeDetailPanel node={nodeDetailQ.data} loopId={run.loop_id} />
        )}
      </div>
    );
  }
  return <HaltedCanvas />;
}

function RunRail({ run, events }: { run: ReturnType<typeof useRun>; events: LoopEvent[] }) {
  return (
    <aside className="run-rail">
      {run.loop_id && <RubricRail loopId={run.loop_id} events={events} />}
      {run.loop_id && <ResearchNotesRail events={events} />}
    </aside>
  );
}

function BakeoffDoneCanvas({ run }: { run: ReturnType<typeof useRun> }) {
  const startLoop = useMutation({
    mutationFn: (executorModel: string) =>
      api.createLoop({
        name: `loop-from-${run.bakeoff_id}`,
        agent_archetype: "solo",
        task_description: "(carried from bake-off)",
        source: { kind: "describe", description: "(carried from bake-off)" },
        eval_source: { kind: "manual", rows: [] },
        strategies: [],
        budget: { usd_cap: 20, max_iters: 30, parallel: 3 },
        models: { executor: executorModel, judge: "openrouter/anthropic/claude-haiku-4.5", mutator: executorModel },
        bakeoff_id: run.bakeoff_id,
      } as any),
  });

  // Auto-suggest winner: first model in the bake-off (real impl would aggregate matrix).
  const winner = run.bakeoff?.models[0] ?? null;

  return (
    <div className="bakeoff-done">
      <Matrix bakeoffId={run.bakeoff_id} />
      {winner && (
        <div className="winner-cta">
          <p className="muted">auto-picked winner: <strong>{winner}</strong></p>
          <button type="button" className="btn-primary" onClick={() => startLoop.mutate(winner)} disabled={startLoop.isPending}>
            {startLoop.isPending ? "starting optimization…" : `start optimization with ${winner}`}
          </button>
          {startLoop.error && <p className="error">{String(startLoop.error)}</p>}
        </div>
      )}
    </div>
  );
}

function HaltedCanvas() {
  return (
    <div className="halted-banner">
      <p>halted · view results</p>
    </div>
  );
}
