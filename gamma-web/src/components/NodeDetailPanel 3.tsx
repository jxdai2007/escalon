import React from "react";
import type { NodeDetail } from "@/lib/types";
import { strategyDisplay } from "@/lib/types";
import { CouncilHistogram } from "./CouncilHistogram";

interface NodeDetailPanelProps {
  node: NodeDetail;
}

export function NodeDetailPanel({ node }: NodeDetailPanelProps) {
  const criterionEntries = Object.entries(node.per_criterion_scores ?? {});

  return (
    <div className="node-detail-panel">
      <section className="node-detail-section">
        <h4>Node</h4>
        <dl className="node-detail-dl">
          <dt>ID</dt>
          <dd><code>{node.id}</code></dd>
          <dt>Strategy</dt>
          <dd>{strategyDisplay(node.strategy)}</dd>
          <dt>Target</dt>
          <dd>{node.target}</dd>
          <dt>Score</dt>
          <dd>{node.score.toFixed(3)}</dd>
          <dt>Delta</dt>
          <dd className={node.delta_from_parent >= 0 ? "delta-pos" : "delta-neg"}>
            {node.delta_from_parent >= 0 ? "+" : ""}
            {node.delta_from_parent.toFixed(3)}
          </dd>
          <dt>Layer</dt>
          <dd>{node.layer}</dd>
          {node.failure_reason && (
            <>
              <dt>Failure</dt>
              <dd className="node-detail-failure">{node.failure_reason}</dd>
            </>
          )}
        </dl>
      </section>

      {criterionEntries.length > 0 && (
        <section className="node-detail-section">
          <h4>Per-criterion scores</h4>
          <dl className="node-detail-dl">
            {criterionEntries.map(([criterion, score]) => (
              <React.Fragment key={criterion}>
                <dt>{criterion.replace(/_/g, "-")}</dt>
                <dd>{(score as number).toFixed(3)}</dd>
              </React.Fragment>
            ))}
          </dl>
        </section>
      )}

      {node.eval_metadata?.council && (
        <section className="node-detail-section">
          <h4>Council distribution</h4>
          <CouncilHistogram data={node.eval_metadata.council} />
        </section>
      )}

      {node.rationale && (
        <section className="node-detail-section">
          <h4>Rationale</h4>
          <p className="node-detail-rationale">{node.rationale}</p>
        </section>
      )}

      {node.diff && (
        <section className="node-detail-section">
          <h4>Diff</h4>
          <pre className="node-detail-diff">{node.diff}</pre>
        </section>
      )}

      {node.worst_traces && node.worst_traces.length > 0 && (
        <section className="node-detail-section">
          <h4>Worst traces</h4>
          <ul className="node-detail-traces">
            {node.worst_traces.map((t, i) => (
              <li key={i} className="node-detail-trace">
                <div className="trace-score">score: {t.score.toFixed(3)}</div>
                <div className="trace-input"><strong>in:</strong> {t.input}</div>
                <div className="trace-output"><strong>out:</strong> {t.output}</div>
                {t.reason && <div className="trace-reason"><strong>reason:</strong> {t.reason}</div>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
