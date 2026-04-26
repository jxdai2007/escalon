import type { LineageNodePosition } from "@/lib/lineage-layout";

interface Props {
  node: LineageNodePosition | null;
  labels: Record<string, { strategy?: string; target?: string; rationale?: string }>;
  criteria?: Record<string, Array<{ name: string; score: number }>>;
  onClose?: () => void;
}

export function LineageDetailPanel({ node, labels, criteria, onClose }: Props) {
  if (!node) return null;
  const label = labels[node.id] ?? {};
  const isSpine = node.kind === "spine" || node.kind === "run";
  const scoreLabel = node.score == null ? "scoring…" : node.score.toFixed(3);
  const pillText = node.kind === "run"
    ? "running"
    : node.plateau
    ? "plateau"
    : node.kind === "veto"
    ? "vetoed"
    : node.kind === "root"
    ? "baseline"
    : "accepted";

  const nodeCrit = criteria?.[node.id] ?? [];

  return (
    <div className="lvr-detail" role="region" aria-label="node detail">
      <div className="lvr-detail-head">
        <div>
          <div className="lvr-detail-strategy">{label.strategy ?? node.id}</div>
          {label.target && (
            <div className="lvr-detail-target">→ {label.target} · layer {node.layer}</div>
          )}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <span className={`lvr-detail-pill ${node.kind}`}>{pillText}</span>
          {onClose && (
            <button type="button" className="lvr-btn ghost" onClick={onClose} aria-label="close">×</button>
          )}
        </div>
      </div>

      {label.rationale && (
        <p className="lvr-detail-rationale">{label.rationale}</p>
      )}

      {nodeCrit.length > 0 && (
        <div className="lvr-detail-rubric">
          <h6>per-criterion · 95% CI</h6>
          {nodeCrit.map((c) => (
            <div key={c.name} className="row">
              <span className="name">{c.name}</span>
              <span className="bar"><div style={{ width: `${c.score * 100}%` }} /></span>
              <span className="score">{c.score.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}

      <div className="lvr-detail-stats">
        <div className="lvr-detail-stat">
          <span className="k">score</span>
          <span className={`v ${isSpine ? "up" : ""}`}>{scoreLabel}</span>
        </div>
        {node.kind !== "root" && node.kind !== "run" && (
          <div className="lvr-detail-stat">
            <span className="k">layer</span>
            <span className="v">{node.layer}</span>
          </div>
        )}
      </div>
    </div>
  );
}
