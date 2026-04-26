import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fmtTokens, fmtUsd, fmtMs, fmtScore } from "./MetricsBanner.format";

interface Props {
  loopId: string;
  baselineScore?: number;
  costCap?: number;
  sparkline?: number[];
}

export function MetricsBoard({ loopId, baselineScore, costCap = 20, sparkline = [] }: Props) {
  const { data, isLoading } = useQuery({
    queryKey: ["loop-metrics", loopId],
    queryFn: () => api.getLoopMetrics(loopId),
    refetchInterval: 5_000,
  });

  if (isLoading || !data) {
    return <div className="lvr-board lvr-board-loading" aria-label="metrics loading" />;
  }

  const totalTokens = data.tokens_in_total + data.tokens_out_total;
  const baseline = data.baseline_score ?? baselineScore ?? sparkline[0] ?? 0;
  const midScore = data.best_score ?? (data.score_ci_low + data.score_ci_high) / 2;
  const delta = data.score_delta ?? (midScore - baseline);
  const ciLabel =
    data.score_ci_low > 0 || data.score_ci_high > 0
      ? `${fmtScore(data.score_ci_low)}–${fmtScore(data.score_ci_high)}`
      : "—";

  const capPct = Math.min(100, (data.cost_usd / costCap) * 100);
  const burnPerIter = sparkline.length > 0 ? data.cost_usd / sparkline.length : 0;
  const sparkMax = Math.max(...sparkline, 1);

  return (
    <div className="lvr-board">
      <div className="lvr-board-card">
        <div className="lvr-board-label">score · 95% CI</div>
        <div className="lvr-board-score">
          {fmtScore(midScore)}
          <span className="lvr-board-ci">±{((data.score_ci_high - data.score_ci_low) / 2).toFixed(2)}</span>
        </div>
        <div className="lvr-board-meta">
          <span className={delta >= 0 ? "delta-up" : "delta-down"}>
            {delta >= 0 ? "+" : ""}{delta.toFixed(2)}
          </span>{" "}
          vs {fmtScore(baseline)} baseline · CI {ciLabel}
        </div>
        <div className="lvr-board-spark">
          {sparkline.map((v, i) => (
            <span key={i} style={{ height: `${(v / sparkMax) * 100}%` }} />
          ))}
        </div>
      </div>

      <div className="lvr-board-card">
        <div className="lvr-board-label">spend</div>
        <div className="lvr-board-row">
          <span className="k">cost</span>
          <span className="v">{fmtUsd(data.cost_usd)}</span>
        </div>
        <div className="lvr-board-row">
          <span className="k">tokens</span>
          <span className="v">{fmtTokens(totalTokens)}</span>
        </div>
        <div className="lvr-board-progress">
          <div className="lvr-board-progress-fill" style={{ width: `${capPct}%` }} />
        </div>
        <div className="lvr-board-progress-meta">
          {capPct.toFixed(0)}% of {fmtUsd(costCap)} cap{burnPerIter > 0 && ` · burn ${fmtUsd(burnPerIter)}/iter`}
        </div>
      </div>

      <div className="lvr-board-card">
        <div className="lvr-board-label">speed</div>
        <div className="lvr-board-row"><span className="k">p50</span><span className="v">{data.latency_ms_p50 != null ? fmtMs(data.latency_ms_p50) : "—"}</span></div>
        <div className="lvr-board-row"><span className="k">p95</span><span className="v">{data.latency_ms_p95 != null ? fmtMs(data.latency_ms_p95) : "—"}</span></div>
        {data.turns_avg != null && (
          <div className="lvr-board-row"><span className="k">turns avg</span><span className="v">{data.turns_avg.toFixed(1)}</span></div>
        )}
      </div>

      {/* New: agentic-selector telemetry — only renders if backend exposes the fields */}
      {(data.n_iters != null || data.selector_steps_total != null) && (
        <div className="lvr-board-card">
          <div className="lvr-board-label">research</div>
          {data.n_iters != null && (
            <div className="lvr-board-row">
              <span className="k">iters</span>
              <span className="v">{data.n_iters}</span>
            </div>
          )}
          {data.n_variants != null && (
            <div className="lvr-board-row">
              <span className="k">variants</span>
              <span className="v">{data.n_variants}</span>
            </div>
          )}
          {data.selector_steps_total != null && (
            <div className="lvr-board-row">
              <span className="k">tool calls</span>
              <span className="v">{data.selector_steps_total}</span>
            </div>
          )}
          {data.compositions_discovered != null && data.compositions_discovered > 0 && (
            <div className="lvr-board-row">
              <span className="k">compositions</span>
              <span className="v">{data.compositions_discovered}</span>
            </div>
          )}
          {data.selector_tools_called && Object.keys(data.selector_tools_called).length > 0 && (() => {
            const sorted = Object.entries(data.selector_tools_called)
              .sort(([, a], [, b]) => (b as number) - (a as number));
            const top = sorted[0];
            return (
              <div className="lvr-board-progress-meta" style={{ marginTop: 8 }}>
                most-called: <strong>{top[0]}</strong> ×{top[1]}
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
}
