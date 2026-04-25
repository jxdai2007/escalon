import React, { useMemo, useState } from "react";
import type { BakeoffResult } from "../../lib/bakeoff";
import { useBakeoff, useBakeoffMatrix } from "../../lib/bakeoff";
import { BakeoffCellDetail } from "./BakeoffCellDetail";

export function BakeoffMatrix({ bakeoffId }: { bakeoffId: string }) {
  const { data: bakeoff } = useBakeoff(bakeoffId);
  const { data: results } = useBakeoffMatrix(bakeoffId);
  const [sortBy, setSortBy] = useState<"score" | "cost" | "ratio">("score");
  const [drill, setDrill] = useState<{ taskId: string; model: string } | null>(null);

  const cells = useMemo(() => {
    const m: Record<string, Record<string, BakeoffResult>> = {};
    for (const r of results ?? []) {
      m[r.model] ??= {};
      m[r.model][r.task_id] = r;
    }
    return m;
  }, [results]);

  const tasks = bakeoff?.tasks.filter(t => t.accepted) ?? [];
  const models = bakeoff?.models ?? [];

  const modelOrder = useMemo(() => {
    return [...models].sort((a, b) => {
      const aRow = Object.values(cells[a] ?? {});
      const bRow = Object.values(cells[b] ?? {});
      const score = (rs: BakeoffResult[]) => rs.reduce((s, r) => s + r.score, 0) / Math.max(rs.length, 1);
      const cost = (rs: BakeoffResult[]) => rs.reduce((s, r) => s + r.cost_usd, 0);
      if (sortBy === "score") return score(bRow) - score(aRow);
      if (sortBy === "cost") return cost(aRow) - cost(bRow);
      return score(bRow) / Math.max(cost(bRow), 1e-6) - score(aRow) / Math.max(cost(aRow), 1e-6);
    });
  }, [cells, models, sortBy]);

  function bgFor(score: number): string {
    const r = Math.round((1 - score) * 200);
    const g = Math.round(score * 200);
    return `rgb(${r},${g},80)`;
  }

  return (
    <div className="bakeoff-matrix">
      <div style={{ display: "flex", gap: 12, marginBottom: 8 }}>
        <span>Sort:</span>
        {(["score", "cost", "ratio"] as const).map(k => (
          <label key={k}>
            <input type="radio" checked={sortBy === k} onChange={() => setSortBy(k)} /> {k}
          </label>
        ))}
      </div>

      <table style={{ borderCollapse: "collapse", fontSize: 12 }}>
        <thead>
          <tr>
            <th></th>
            {tasks.map(t => (
              <th key={t.id} style={{ minWidth: 100, padding: 4, textAlign: "left" }}>
                <span title={t.title}>{t.title.slice(0, 20)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {modelOrder.map(m => (
            <tr key={m}>
              <td style={{ padding: 4, fontWeight: "bold" }}>{m}</td>
              {tasks.map(t => {
                const cell = cells[m]?.[t.id];
                return (
                  <td key={t.id}
                      onClick={() => cell && setDrill({ taskId: t.id, model: m })}
                      style={{
                        background: cell ? bgFor(cell.score) : "#222",
                        cursor: cell ? "pointer" : "default",
                        color: "white",
                        padding: 4, minWidth: 90, textAlign: "center",
                      }}>
                    {cell ? `${cell.score.toFixed(2)}` : "—"}
                    {cell && <div style={{ fontSize: 10, opacity: 0.8 }}>${cell.cost_usd.toFixed(3)}</div>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>

      {drill && (
        <BakeoffCellDetail
          bakeoffId={bakeoffId}
          taskId={drill.taskId}
          model={drill.model}
          onClose={() => setDrill(null)}
        />
      )}
    </div>
  );
}
