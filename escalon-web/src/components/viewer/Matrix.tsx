import { useMemo, useState } from "react";
import type { BakeoffResult } from "../../lib/bakeoff";
import { useBakeoff, useBakeoffMatrix } from "../../lib/bakeoff";
import { CellDetail } from "./CellDetail";
import { fmtTokens, fmtUsd, fmtMs, fmtPct, fmtScore } from "./MetricsBanner.format";

const SORTS = ["score", "cost", "ratio"] as const;
type Sort = (typeof SORTS)[number];

export function Matrix({ bakeoffId }: { bakeoffId: string }) {
  const { data: bakeoff } = useBakeoff(bakeoffId);
  const { data: results } = useBakeoffMatrix(bakeoffId);
  const [sortBy, setSortBy] = useState<Sort>("score");
  const [drill, setDrill] = useState<{ taskId: string; model: string } | null>(null);

  const cells = useMemo(() => {
    const m: Record<string, Record<string, BakeoffResult>> = {};
    for (const r of results ?? []) {
      m[r.model] ??= {};
      m[r.model][r.task_id] = r;
    }
    return m;
  }, [results]);

  const tasks = bakeoff?.tasks.filter((t) => t.accepted) ?? [];
  const models = bakeoff?.models ?? [];

  const modelOrder = useMemo(() => {
    return [...models].sort((a, b) => {
      const aRow = Object.values(cells[a] ?? {});
      const bRow = Object.values(cells[b] ?? {});
      const score = (rs: BakeoffResult[]) =>
        rs.reduce((s, r) => s + r.score, 0) / Math.max(rs.length, 1);
      const cost = (rs: BakeoffResult[]) =>
        rs.reduce((s, r) => s + r.cost_usd, 0);
      if (sortBy === "score") return score(bRow) - score(aRow);
      if (sortBy === "cost") return cost(aRow) - cost(bRow);
      return (
        score(bRow) / Math.max(cost(bRow), 1e-6) -
        score(aRow) / Math.max(cost(aRow), 1e-6)
      );
    });
  }, [cells, models, sortBy]);

  function band(score: number): "lo" | "mid" | "hi" {
    if (score < 0.4) return "lo";
    if (score < 0.7) return "mid";
    return "hi";
  }

  return (
    <div className="bakeoff-matrix">
      <div className="bakeoff-head">
        <h2 className="bakeoff-title">model × task</h2>
        <div className="bakeoff-sort" role="tablist" aria-label="Sort by">
          <span className="bakeoff-sort-label">sort</span>
          {SORTS.map((k) => (
            <button
              key={k}
              type="button"
              className={sortBy === k ? "active" : ""}
              onClick={() => setSortBy(k)}
              role="tab"
              aria-selected={sortBy === k}
            >
              {k}
            </button>
          ))}
        </div>
        <span className="bakeoff-meta">
          {models.length} models · {tasks.length} tasks
        </span>
      </div>

      <div className="bakeoff-table-wrap">
        <table className="bakeoff-table">
          <thead>
            <tr>
              <th className="bk-corner" />
              {tasks.map((t) => (
                <th key={t.id} title={t.title}>
                  {t.title.length > 24 ? `${t.title.slice(0, 24)}…` : t.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {modelOrder.map((m) => (
              <tr key={m}>
                <td className="bk-row-label">{m}</td>
                {tasks.map((t) => {
                  const cell = cells[m]?.[t.id];
                  if (!cell) {
                    return (
                      <td key={t.id} className="bk-cell empty">
                        —
                      </td>
                    );
                  }
                  const b = band(cell.score);
                  const w = Math.max(0, Math.min(1, cell.score)) * 100;
                  return (
                    <td
                      key={t.id}
                      className={`bk-cell ${b}`}
                      onClick={() => setDrill({ taskId: t.id, model: m })}
                    >
                      <span className="bk-cell-score">
                        {cell.score.toFixed(2)}
                      </span>
                      <span className="bk-cell-cost">
                        ${cell.cost_usd.toFixed(3)}
                      </span>
                      {(cell as BakeoffResult & { tokens_in?: number; tokens_out?: number; model_cost_usd?: number; cap_hit_pct?: number; score_per_1k_tok?: number }).tokens_in != null && (
                        <>
                          <span className="bk-cell-atom">
                            {fmtTokens(((cell as any).tokens_in ?? 0) + ((cell as any).tokens_out ?? 0))}
                          </span>
                          <span className="bk-cell-atom">
                            {fmtPct((cell as any).cap_hit_pct ?? 0)}
                          </span>
                          <span className="bk-cell-atom">
                            {fmtUsd((cell as any).model_cost_usd ?? 0)}
                          </span>
                          <span className="bk-cell-atom">
                            {fmtMs(cell.latency_ms)}
                          </span>
                          <span className="bk-cell-atom">
                            {fmtScore((cell as any).score_per_1k_tok ?? 0)}/k
                          </span>
                        </>
                      )}
                      <span
                        className="bk-cell-bar"
                        style={{ width: `${w}%` }}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {drill && (
        <CellDetail
          bakeoffId={bakeoffId}
          taskId={drill.taskId}
          model={drill.model}
          onClose={() => setDrill(null)}
        />
      )}
    </div>
  );
}
