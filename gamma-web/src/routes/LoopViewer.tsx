import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useLoopEvents } from "../lib/sse";
import { useLoopStore } from "../store/useLoopStore";
import { LineageTree } from "../components/LineageTree";
import { EventLog } from "../components/EventLog";
import { CurrentBestCard } from "../components/CurrentBestCard";
import { DirectiveForm } from "../components/DirectiveForm";
import { NodeDetailPanel } from "../components/NodeDetailPanel";
import type { LineageNode, LoopEvent } from "../lib/types";

const DEFAULT_STRATEGIES = [
  "prompt_rewrite",
  "self_refine",
  "critic_insert",
  "context_compress",
  "self_consistency",
];

export default function LoopViewer() {
  const { loopId = "" } = useParams<{ loopId: string }>();
  const selectedNodeId = useLoopStore((s) => s.selectedNodeId);
  const setSelectedNodeId = useLoopStore((s) => s.setSelectedNodeId);
  const eventCursors = useLoopStore((s) => s.eventCursors);
  const setEventCursor = useLoopStore((s) => s.setEventCursor);

  const [events, setEvents] = useState<LoopEvent[]>([]);

  const { data: tree } = useQuery({
    queryKey: ["tree", loopId],
    queryFn: () => api.getTree(loopId),
    refetchInterval: 3000,
    enabled: Boolean(loopId),
  });

  useLoopEvents(
    loopId || null,
    (ev) => {
      setEvents((prev) => [...prev, ev]);
      setEventCursor(loopId, ev.sequence_id);
    },
    eventCursors[loopId] ?? 0,
  );

  const nodes: LineageNode[] = tree?.nodes ?? [];
  const baselineNode = nodes.find((n) => n.source === "root");
  const baselineScore = baselineNode?.score ?? 0;
  const bestNode =
    nodes
      .filter((n) => n.accepted)
      .sort((a, b) => b.score - a.score)[0] ?? null;

  const targets = Array.from(
    new Set(nodes.map((n) => n.target).filter(Boolean)),
  );

  return (
    <div className="flex flex-1 overflow-hidden relative">
      <section className="flex-1 overflow-hidden bg-bg">
        <LineageTree
          nodes={nodes}
          selectedNodeId={selectedNodeId}
          onNodeClick={setSelectedNodeId}
        />
      </section>

      <aside className="w-[var(--right-rail-w)] border-l border-border flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-border">
          <p className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
            events
          </p>
          <EventLog events={events} />
        </div>

        <div className="px-5 py-4 border-b border-border">
          <p className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
            current best
          </p>
          <CurrentBestCard
            node={bestNode}
            baselineScore={baselineScore}
            onOpenDetail={setSelectedNodeId}
          />
        </div>

        <div className="px-5 py-4 flex-1 overflow-auto">
          <p className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
            propose strategy
          </p>
          <DirectiveForm
            loopId={loopId}
            strategies={DEFAULT_STRATEGIES}
            targets={targets.length > 0 ? targets : ["baseline"]}
            onSubmit={async (d) => {
              await api.submitDirective(loopId, d);
            }}
          />
        </div>
      </aside>

      <NodeDetailPanel
        loopId={loopId}
        nodeId={selectedNodeId}
        onClose={() => setSelectedNodeId(null)}
      />
    </div>
  );
}
