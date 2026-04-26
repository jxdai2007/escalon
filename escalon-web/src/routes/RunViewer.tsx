import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { Matrix } from "@/components/viewer/Matrix";
import { RubricRail } from "@/components/viewer/RubricRail";
import { ResearchNotesRail } from "@/components/viewer/ResearchNotesRail";
import { MetricsBoard } from "@/components/viewer/MetricsBoard";
import { PipelineProgress } from "@/components/viewer/PipelineProgress";
import { LineageTreeLive } from "@/components/viewer/LineageTreeLive";
import { EventTicker } from "@/components/viewer/EventTicker";
import { ExportPanel } from "@/components/ExportPanel";
import { useRun } from "@/lib/run-entity";
import { api } from "@/lib/api";
import type { LoopEvent } from "@/lib/types";
import type { LineageInput } from "@/lib/lineage-layout";
import type { LineageNode } from "@/lib/types";
import type { SimMetaPeriods } from "@/lib/sim-data";

function lineageInputsFromTree(
  tree: { nodes: LineageNode[] } | undefined,
): LineageInput[] {
  if (!tree) return [];
  return tree.nodes.map((n) => ({
    id: n.id,
    layer: n.layer,
    score: typeof n.score === "number" ? n.score : null,
    kind:
      n.parent_id == null
        ? "root"
        : n.accepted
        ? "spine"
        : "veto",
  }));
}

function lineageLabelsFromTree(
  tree: { nodes: LineageNode[] } | undefined,
): Record<string, { strategy?: string; target?: string; rationale?: string }> {
  if (!tree) return {};
  const out: Record<string, { strategy?: string; target?: string; rationale?: string }> = {};
  for (const n of tree.nodes) {
    out[n.id] = {
      strategy: n.strategy,
      target: n.target,
      rationale: n.rationale,
    };
  }
  return out;
}

// ── Pure gate helper (testable, no React) ─────────────────────
// Renders "run not found" only when there's an explicit error or
// when BOTH bakeoff and loop are absent. A loop-only past run
// (current optimize flow) has no parent bakeoff and must still render.
export function shouldShowRunNotFound(run: {
  error: unknown;
  bakeoff: unknown;
  loop: unknown;
}): boolean {
  return Boolean(run.error) || (!run.bakeoff && !run.loop);
}

function metaPeriodsFromEvents(_events: unknown[]): SimMetaPeriods {
  return {
    evaluator: [
      { from_layer: 0, to_layer: 999, label: "default evaluator", kind: "crowd" },
    ],
    rubric: [
      { from_layer: 0, to_layer: 999, version: "v1", label: "v1" },
    ],
    flags: [],
  };
}

function useResumeMutation(loopId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => loopId ? api.resume(loopId) : Promise.reject(new Error("no loop")),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["loops"] });
      if (loopId) {
        qc.invalidateQueries({ queryKey: ["loop-events", loopId] });
        qc.invalidateQueries({ queryKey: ["loop", loopId, "tree"] });
      }
    },
  });
}

export default function RunViewer() {
  const params = useParams();
  const urlId = params.id ?? "";
  const run = useRun(urlId);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const resumeMutation = useResumeMutation(run.loop_id);

  async function handleDownloadExport() {
    if (!run.loop_id || exportBusy) return;
    setExportError(null);
    setExportBusy(true);
    try {
      const { blob, filename } = await api.exportLoop(run.loop_id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setExportError(e instanceof Error ? e.message : "export failed");
      // Fall back to opening the side panel so the user can still grab the
      // python/spec/mcp artifacts individually.
      setExportOpen(true);
    } finally {
      setExportBusy(false);
    }
  }

  const events = useQuery({
    queryKey: ["loop-events", run.loop_id],
    queryFn: () => (run.loop_id ? api.listEvents(run.loop_id) : Promise.resolve({ events: [] as LoopEvent[] })),
    enabled: !!run.loop_id,
    refetchInterval: run.phase === "loop_running" ? 5_000 : false,
  });

  if (run.isLoading) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", urlId]} />
        <div className="real-page"><p className="muted">loading…</p></div>
      </main>
    );
  }

  if (shouldShowRunNotFound(run)) {
    return (
      <main className="main">
        <AppHeader crumbs={["workspace", "runs", urlId]} />
        <div className="real-page"><p className="error">run not found</p></div>
      </main>
    );
  }

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", run.bakeoff?.id ?? run.bakeoff_id ?? urlId]} />
      <div className="run-shell">
        <RunTopBar
          run={run}
          onResume={() => resumeMutation.mutate()}
          onDownloadExport={handleDownloadExport}
          exportBusy={exportBusy}
          exportError={exportError}
          resumeBusy={resumeMutation.isPending}
        />
        <div className="run-body">
          <RunMain run={run} events={events.data?.events ?? []} />
          <RunRail
            run={run}
            events={events.data?.events ?? []}
            exportOpen={exportOpen}
            onCloseExport={() => setExportOpen(false)}
          />
        </div>
      </div>
    </main>
  );
}

// ── Pure pill helpers (testable) ──────────────────────────────
// Maps phase + halt_reason → display text and a CSS variant class.
// Variants: "complete" (mint), "plateau" (amber, default), "halted"
// (slate), "live" (amber pulse). The default amber covers plateau,
// budget_*, user, network_error, and other recoverable halts.
export function pillText(
  phase: string,
  halt_reason: string | null | undefined,
): string {
  if (phase === "loop_done" && halt_reason) return halt_reason;
  if (phase === "loop_done") return "done";
  return phase;
}

export function pillVariant(
  phase: string,
  halt_reason: string | null | undefined,
): "live" | "complete" | "plateau" | "halted" {
  if (phase === "loop_running") return "live";
  if (phase === "loop_done") {
    if (!halt_reason) return "complete";
    if (halt_reason === "plateau") return "plateau";
    if (halt_reason === "user") return "halted";
    return "plateau";
  }
  return "halted";
}

// Truncate a loop_id (uuid/slug) for compact display in the top bar.
// Keeps the leading + trailing 4 chars when long enough; otherwise
// returns the original.
export function truncateLoopId(id: string): string {
  if (id.length <= 12) return id;
  return `${id.slice(0, 8)}…${id.slice(-4)}`;
}

function RunTopBar({
  run,
  onResume,
  onDownloadExport,
  exportBusy,
  exportError,
  resumeBusy,
}: {
  run: ReturnType<typeof useRun>;
  onResume: () => void;
  onDownloadExport: () => void;
  exportBusy: boolean;
  exportError: string | null;
  resumeBusy: boolean;
}) {
  const isTerminal = run.phase === "loop_done";
  const text = pillText(run.phase, run.loop?.halt_reason);
  const variant = pillVariant(run.phase, run.loop?.halt_reason);
  return (
    <header className="run-top-bar">
      <span className={`status-pill status-pill-${variant}`}>{text}</span>
      {run.loop_id && (
        <span className="run-id" title={run.loop_id}>
          {truncateLoopId(run.loop_id)}
        </span>
      )}
      {isTerminal && run.loop_id && (
        <span className="run-top-bar-actions">
          <button
            type="button"
            className="btn-ghost"
            onClick={onResume}
            disabled={resumeBusy}
            title="continue the loop from this lineage"
          >
            ↺ {resumeBusy ? "resuming…" : "resume"}
          </button>
          <button
            type="button"
            className="btn-ghost"
            onClick={onDownloadExport}
            disabled={exportBusy}
            title="download zip: README + agent_spec.json + invoke.py + lineage + judge votes"
          >
            ↓ {exportBusy ? "packaging…" : "export"}
          </button>
          {exportError && (
            <span className="error" title={exportError}>
              export failed
            </span>
          )}
        </span>
      )}
    </header>
  );
}

function RunMain({ run, events }: { run: ReturnType<typeof useRun>; events: LoopEvent[] }) {
  const isLive = run.phase === "loop_running";

  const lineageTree = useQuery({
    queryKey: ["loop", run.loop_id, "tree"],
    queryFn: () => api.getTree(run.loop_id!),
    enabled: !!run.loop_id && (run.phase === "loop_running" || run.phase === "loop_done"),
    refetchInterval: isLive ? 5_000 : false,
  });

  if (run.phase === "bakeoff_running") {
    return <Matrix bakeoffId={run.bakeoff_id} />;
  }
  if (run.phase === "bakeoff_done") {
    return <BakeoffDoneCanvas run={run} />;
  }
  if (run.phase === "loop_running" || run.phase === "loop_done") {
    return (
      <div className="loop-running-canvas">
        {run.loop_id && (
          <MetricsBoard
            loopId={run.loop_id}
            baselineScore={run.loop?.baseline_score}
            costCap={20}
            sparkline={run.loop?.score_by_layer ?? []}
          />
        )}
        <PipelineProgress events={events} halted={run.phase === "loop_done"} iters={run.loop?.iters} />
        {run.loop_id && (
          <LineageTreeLive
            nodes={lineageInputsFromTree(lineageTree.data)}
            meta={metaPeriodsFromEvents(events)}
            labels={lineageLabelsFromTree(lineageTree.data)}
            initialSelected={null}
            loopId={run.loop_id}
          />
        )}
      </div>
    );
  }
  return <HaltedCanvas />;
}

function RunRail({
  run,
  events,
  exportOpen,
  onCloseExport,
}: {
  run: ReturnType<typeof useRun>;
  events: LoopEvent[];
  exportOpen: boolean;
  onCloseExport: () => void;
}) {
  const isLive = run.phase === "loop_running";
  return (
    <aside className="run-rail">
      {exportOpen && run.loop_id && (
        <div className="run-rail-export-panel">
          <button
            type="button"
            className="run-rail-export-close"
            onClick={onCloseExport}
            aria-label="close export panel"
          >
            ×
          </button>
          <ExportPanel loopId={run.loop_id} />
        </div>
      )}
      <EventTicker events={events} live={isLive} />
      {run.loop_id && <RubricRail loopId={run.loop_id} events={events} />}
      {run.loop_id && <ResearchNotesRail events={events} live={isLive} />}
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
