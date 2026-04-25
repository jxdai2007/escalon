import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { NodeDetail } from "../lib/types";

interface NodeDetailPanelProps {
  loopId: string;
  nodeId: string | null;
  onClose: () => void;
}

export function NodeDetailPanel({
  loopId,
  nodeId,
  onClose,
}: NodeDetailPanelProps) {
  const { data: node } = useQuery({
    queryKey: ["node", loopId, nodeId],
    queryFn: () => (nodeId ? api.getNode(loopId, nodeId) : Promise.resolve(null)),
    enabled: Boolean(nodeId),
  });

  useEffect(() => {
    if (!nodeId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [nodeId, onClose]);

  if (!nodeId) return null;

  return (
    <aside className="fixed right-0 top-0 h-full w-[var(--node-detail-w)] bg-surface border-l border-border z-20 flex flex-col shadow-[var(--shadow-md)]">
      <header className="flex items-center justify-between px-5 py-4 border-b border-border">
        <div>
          <p className="text-[11px] uppercase tracking-wider text-text-muted">
            node
          </p>
          <h3 className="font-mono text-base mt-0.5">{nodeId}</h3>
        </div>
        <button
          onClick={onClose}
          aria-label="close"
          className="text-text-secondary hover:text-text-primary text-xl leading-none w-8 h-8 rounded hover:bg-surface-hover"
        >
          ×
        </button>
      </header>

      {!node ? (
        <p className="px-5 py-4 text-xs text-text-muted font-mono">loading…</p>
      ) : (
        <NodeBody node={node} />
      )}
    </aside>
  );
}

function NodeBody({ node }: { node: NodeDetail }) {
  const isRegression = Boolean(node.failure_reason?.includes("regression"));
  const delta = node.delta_from_parent;
  const positive = delta >= 0;

  return (
    <>
      {isRegression && (
        <div className="px-5 py-2 bg-[color:var(--color-regression)]/10 border-b border-[color:var(--color-regression)] text-xs font-mono">
          <span className="text-[color:var(--color-regression)]">● </span>
          regression detected — score dropped from parent
        </div>
      )}

      <div className="flex-1 overflow-auto px-5 py-4 space-y-5">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
          <Meta label="strategy" value={node.strategy || "—"} />
          <Meta label="target" value={node.target || "—"} />
          <Meta label="layer" value={String(node.layer)} />
          <Meta label="source" value={node.source} />
        </dl>

        <section>
          <SectionHead>score</SectionHead>
          <p className="font-mono text-2xl leading-none mt-1">
            {node.score.toFixed(3)}{" "}
            <span
              className={`text-sm ${
                positive
                  ? "text-[color:var(--color-status-accepted)]"
                  : "text-[color:var(--color-status-rejected)]"
              }`}
            >
              ({positive ? "+" : ""}
              {delta.toFixed(3)})
            </span>
          </p>
          {node.per_criterion_scores &&
            Object.keys(node.per_criterion_scores).length > 0 && (
              <ul className="mt-3 space-y-1 font-mono text-xs">
                {Object.entries(node.per_criterion_scores).map(([k, v]) => (
                  <li key={k} className="flex justify-between">
                    <span className="text-text-secondary">{k}</span>
                    <span>{v.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            )}
        </section>

        {node.rationale && (
          <section>
            <SectionHead>rationale</SectionHead>
            <p className="text-xs text-text-secondary leading-relaxed mt-1">
              {node.rationale}
            </p>
          </section>
        )}

        {node.diff_from_parent &&
          Object.keys(node.diff_from_parent).length > 0 && (
            <section>
              <SectionHead>diff from parent</SectionHead>
              <pre className="mt-1 font-mono text-[11px] bg-bg border border-border rounded p-3 overflow-auto max-h-64 whitespace-pre-wrap text-text-secondary">
                {JSON.stringify(node.diff_from_parent, null, 2)}
              </pre>
            </section>
          )}

        {!node.accepted && node.worst_traces && node.worst_traces.length > 0 && (
          <section>
            <SectionHead>worst failing examples</SectionHead>
            <div className="mt-1 space-y-3">
              {node.worst_traces.slice(0, 3).map((t, i) => (
                <div
                  key={i}
                  className="border-l-2 border-[color:var(--color-status-rejected)] pl-3 text-xs font-mono"
                >
                  <p className="text-text-muted truncate">
                    input: {JSON.stringify(t.input)}
                  </p>
                  <p className="text-text-secondary mt-1 line-clamp-3">
                    output: {(t.output ?? "(no output)").slice(0, 240)}
                  </p>
                  {t.rubric_score !== null && (
                    <p className="text-text-muted mt-1">
                      score: {t.rubric_score.toFixed(2)}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wider text-text-muted">
        {label}
      </dt>
      <dd className="font-mono text-xs mt-0.5">{value}</dd>
    </div>
  );
}

function SectionHead({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-[11px] uppercase tracking-wider text-text-muted">
      {children}
    </p>
  );
}
