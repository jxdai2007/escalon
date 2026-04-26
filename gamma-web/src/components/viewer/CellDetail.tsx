import React from "react";
import { useCell, useBakeoff } from "../../lib/bakeoff";
import { CouncilHistogram } from "../CouncilHistogram";

export function BakeoffCellDetail({
  bakeoffId, taskId, model, onClose,
}: { bakeoffId: string; taskId: string; model: string; onClose: () => void }) {
  const { data: cell, isLoading } = useCell(bakeoffId, taskId, model);
  const { data: bakeoff } = useBakeoff(bakeoffId);
  const task = bakeoff?.tasks.find(t => t.id === taskId);

  return (
    <div className="bakeoff-cell-detail" style={{
      position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
    }}
         onClick={onClose}>
      <div style={{ background: "var(--bg)", padding: 24, maxWidth: 800, maxHeight: "80vh", overflow: "auto" }}
           onClick={(e) => e.stopPropagation()}>
        <button onClick={onClose} style={{ float: "right" }}>×</button>
        <h3>{task?.title} · <code>{model}</code></h3>
        {isLoading && <p>Loading…</p>}
        {cell && (
          <>
            <p>Score: <strong>{cell.score.toFixed(2)}</strong> · Cost ${cell.cost_usd.toFixed(4)} · {cell.latency_ms}ms</p>
            <h4>Per-criterion</h4>
            <ul>
              {Object.entries(cell.per_criterion).map(([k, v]) => (
                <li key={k}>{k}: {v.toFixed(2)}</li>
              ))}
            </ul>
            <h4>Model output</h4>
            <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{cell.output}</pre>
            {task?.ideal_output && (
              <>
                <h4>Ideal output ({task.ideal_output_source})</h4>
                <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{task.ideal_output}</pre>
              </>
            )}
            {(cell.eval_metadata as any)?.council && (
              <>
                <h4>Council distribution</h4>
                <CouncilHistogram data={(cell.eval_metadata as any).council} />
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
