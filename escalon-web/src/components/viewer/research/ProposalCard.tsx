import type { StrategyProposalPayload } from "@/lib/types";

interface Props {
  payload: StrategyProposalPayload;
  onApprove?: (proposalId: string) => void;
  onReject?: (proposalId: string) => void;
}

const STRATEGY_GLYPH: Record<string, string> = {
  "prompt-rewrite":    "✎",
  "self-refine":       "↻",
  "critic-insert":     "⊕",
  "self-consistency":  "≡",
  "context-compress":  "▣",
};

export function ProposalCard({ payload, onApprove, onReject }: Props) {
  const glyph = STRATEGY_GLYPH[payload.name] ?? "✦";
  const status = payload.status === "pending" ? "pending" : payload.status.replace("_", " ");
  const isPending = payload.status === "pending";

  return (
    <div className="lvr-proposal">
      <div className="lvr-proposal-head">
        <span className="lvr-proposal-glyph">{glyph}</span>
        <span className="lvr-proposal-name">{payload.name}</span>
        <span className="lvr-proposal-meta">{status}</span>
      </div>
      <div className="lvr-proposal-desc">{payload.description}</div>
      <div className="lvr-proposal-foot">
        <span>{payload.estimated_effort} effort</span>
        <span className="auth">authority {payload.authority_score.toFixed(2)}</span>
      </div>
      {isPending && (
        <div className="lvr-proposal-actions">
          <button
            type="button"
            className="lvr-btn primary"
            onClick={() => onApprove?.(payload.proposal_id)}
          >
            approve
          </button>
          <button
            type="button"
            className="lvr-btn ghost"
            onClick={() => onReject?.(payload.proposal_id)}
          >
            reject
          </button>
        </div>
      )}
    </div>
  );
}
