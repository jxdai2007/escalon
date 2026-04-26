import { useQuery } from "@tanstack/react-query";
import type { LineageNodePosition } from "@/lib/lineage-layout";
import { api } from "@/lib/api";
import { strategyDisplay } from "@/lib/types";
import type { NodeDetail } from "@/lib/types";

/**
 * Pure resolver — pick the best available strategy/target/rationale for a
 * node, in priority order: NodeDetail (live fetch) > caller labels > raw id.
 * Exported for testing.
 */
export function resolveNodeLabel(
  nodeId: string,
  detail?: Partial<Pick<NodeDetail, "strategy" | "target" | "rationale">> | null,
  label?: { strategy?: string; target?: string; rationale?: string },
): { strategy: string; target?: string; rationale?: string } {
  return {
    strategy: strategyDisplay(detail?.strategy ?? label?.strategy ?? nodeId),
    target: detail?.target ?? label?.target,
    rationale: detail?.rationale ?? label?.rationale,
  };
}

interface Props {
  node: LineageNodePosition | null;
  labels: Record<string, { strategy?: string; target?: string; rationale?: string }>;
  /** Optional explicit per-criterion override (used by the sim viewer). */
  criteria?: Record<string, Array<{ name: string; score: number }>>;
  /** When provided, the panel fetches full NodeDetail (diff, judge votes,
   * per-criterion CIs) for the selected node. */
  loopId?: string | null;
  onClose?: () => void;
}

export function LineageDetailPanel({ node, labels, criteria, loopId, onClose }: Props) {
  // Hooks must run unconditionally — query is gated via `enabled`.
  const detailQuery = useQuery({
    queryKey: ["loop", loopId, "node", node?.id],
    queryFn: () => api.getNode(loopId!, node!.id),
    enabled: Boolean(loopId && node?.id),
  });

  if (!node) return null;
  const label = labels[node.id] ?? {};
  const detail: NodeDetail | undefined = detailQuery.data;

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

  // Strategy name is REQUIRED — show on every node regardless of pass/fail.
  const { strategy: strategyName, target: targetName, rationale } =
    resolveNodeLabel(node.id, detail, label);

  // Per-criterion: prefer prop override, then NodeDetail council scores,
  // then NodeDetail rubric scores, then per_criterion_scores.
  const propCrit = criteria?.[node.id] ?? [];
  const detailCrit: Array<{ name: string; score: number }> = (() => {
    if (propCrit.length > 0) return propCrit;
    const fromCouncil = detail?.eval_metadata?.per_criterion_council;
    const fromRubric = detail?.eval_metadata?.per_criterion_rubric;
    const fromBase = detail?.per_criterion_scores;
    const src = fromCouncil ?? fromRubric ?? fromBase ?? {};
    return Object.entries(src).map(([name, score]) => ({ name, score: Number(score) }));
  })();

  const council = detail?.eval_metadata?.council;
  const seats = council?.seats ?? [];
  const diff = detail?.diff ?? null;

  return (
    <div className="lvr-detail" role="region" aria-label="node detail">
      <div className="lvr-detail-head">
        <div>
          <div className="lvr-detail-strategy">{strategyName}</div>
          {targetName && (
            <div className="lvr-detail-target">→ {targetName} · layer {node.layer}</div>
          )}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <span className={`lvr-detail-pill ${node.kind}`}>{pillText}</span>
          {onClose && (
            <button type="button" className="lvr-btn ghost" onClick={onClose} aria-label="close">×</button>
          )}
        </div>
      </div>

      {rationale && (
        <p className="lvr-detail-rationale">{rationale}</p>
      )}

      {detail?.failure_reason && (
        <p className="lvr-detail-rationale" style={{ color: "var(--color-status-rejected, #ff6b8a)" }}>
          rejected: {detail.failure_reason}
        </p>
      )}

      {detailCrit.length > 0 && (
        <div className="lvr-detail-rubric">
          <h6>per-criterion · 95% CI</h6>
          {detailCrit.map((c) => (
            <div key={c.name} className="row">
              <span className="name">{c.name}</span>
              <span className="bar"><div style={{ width: `${Math.max(0, Math.min(1, c.score)) * 100}%` }} /></span>
              <span className="score">{c.score.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}

      {diff && (
        <div className="lvr-detail-rubric">
          <h6>prompt diff</h6>
          <pre style={{
            margin: 0,
            padding: "8px",
            background: "var(--color-surface-2, #161616)",
            border: "1px solid var(--color-border-strong, #2a2a2a)",
            borderRadius: 3,
            fontSize: 11,
            lineHeight: 1.4,
            maxHeight: 220,
            overflow: "auto",
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}>{diff}</pre>
        </div>
      )}

      {seats.length > 0 && (
        <div className="lvr-detail-rubric">
          <h6>judge votes · {council?.n_returned ?? seats.length}/{council?.n_intended ?? seats.length}{council?.consensus === false ? " · split" : ""}</h6>
          {seats.slice(0, 8).map((s, i) => (
            <div key={`${s.model}-${s.persona}-${i}`} className="row">
              <span className="name" title={s.justification ?? ""}>
                {s.persona} · {s.model.split("/").pop()}
              </span>
              <span className="bar"><div style={{ width: `${Math.max(0, Math.min(1, Number(s.score))) * 100}%` }} /></span>
              <span className="score">{Number(s.score).toFixed(2)}</span>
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
        {detail?.score_ci_low != null && detail?.score_ci_high != null && (
          <div className="lvr-detail-stat">
            <span className="k">95% CI</span>
            <span className="v">{detail.score_ci_low.toFixed(2)}–{detail.score_ci_high.toFixed(2)}</span>
          </div>
        )}
        {detail?.cost_usd != null && detail.cost_usd > 0 && (
          <div className="lvr-detail-stat">
            <span className="k">cost</span>
            <span className="v">${detail.cost_usd.toFixed(4)}</span>
          </div>
        )}
      </div>

      {detailQuery.isLoading && loopId && (
        <p className="muted" style={{ fontSize: 11, marginTop: 8 }}>loading detail…</p>
      )}
    </div>
  );
}
