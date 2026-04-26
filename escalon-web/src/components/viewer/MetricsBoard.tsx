import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { LoopListEntry, LoopMetrics } from "@/lib/types";
import { fmtScore } from "./MetricsBanner.format";
import { fmtTokens } from "./MetricsBanner.format";
import {
  DASH,
  burnPerIter,
  capFraction,
  computeSavings,
  fmtMsOrDash,
  fmtTokensOrDash,
  fmtTurnsOrDash,
  fmtUsdOrDash,
  pickPositive,
} from "./MetricsBoard.format";

interface Props {
  loopId: string;
  baselineScore?: number;
  costCap?: number;
  sparkline?: number[];
  /** When provided, skips the API queries and renders directly from mock data.
   * Used by the sim viewer (`/runs/sim/loop`) to populate without a backend. */
  simData?: { metrics: LoopMetrics; loopEntry?: LoopListEntry };
}

export function MetricsBoard({ loopId, baselineScore, costCap = 20, sparkline = [], simData }: Props) {
  const live = useQuery({
    queryKey: ["loop-metrics", loopId],
    queryFn: () => api.getLoopMetrics(loopId),
    refetchInterval: 5_000,
    enabled: !simData,
  });

  // Fallback source for past runs: the loop list entry sometimes carries
  // cost_usd / tokens_total / iters when the lineage-node aggregate is empty.
  const liveEntry = useQuery({
    queryKey: ["loop-entry", loopId],
    queryFn: () => api.getLoop(loopId),
    refetchInterval: 30_000,
    enabled: !simData,
  });

  const data = simData?.metrics ?? live.data;
  const loopEntry = simData?.loopEntry ?? liveEntry.data;
  const isLoading = !simData && live.isLoading;

  if (isLoading || !data) {
    return <div className="lvr-board lvr-board-loading" aria-label="metrics loading" />;
  }

  // Score block — zero is a legitimate score, so format directly.
  const baseline = data.baseline_score ?? baselineScore ?? loopEntry?.baseline_score ?? sparkline[0] ?? 0;
  const midScore = data.best_score ?? loopEntry?.best_score ?? (data.score_ci_low + data.score_ci_high) / 2;
  const delta = data.score_delta ?? (midScore - baseline);
  const ciLabel =
    data.score_ci_low > 0 || data.score_ci_high > 0
      ? `${fmtScore(data.score_ci_low)}–${fmtScore(data.score_ci_high)}`
      : DASH;

  // Spend block — coalesce LoopMetrics → LoopListEntry → null
  const totalTokensFromMetrics = data.tokens_in_total + data.tokens_out_total;
  const totalTokens = pickPositive(totalTokensFromMetrics, loopEntry?.tokens_total);
  const cost = pickPositive(data.cost_usd, loopEntry?.cost_usd);
  const itersForBurn = pickPositive(data.n_iters, loopEntry?.iters, sparkline.length || null);
  const capFrac = capFraction(cost, costCap);
  const burn = burnPerIter(cost, itersForBurn);
  const sparkMax = Math.max(...sparkline, 1);

  // Savings vs baseline. Tokens & turns: lower is better, so positive
  // `absolute` means improvement.
  const tokenSavings = computeSavings(data.baseline_tokens_per_sample, data.optimized_tokens_per_sample);
  const turnSavings = computeSavings(data.baseline_turns_avg, data.optimized_turns_avg);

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
          <span className="v">{fmtUsdOrDash(cost)}</span>
        </div>
        <div className="lvr-board-row">
          <span className="k">tokens</span>
          <span className="v">{fmtTokensOrDash(totalTokens)}</span>
        </div>
        {tokenSavings && (
          <div className="lvr-board-row lvr-board-savings-row">
            <span className="k">saved/sample</span>
            <span className="v">
              <span className={`lvr-savings ${tokenSavings.absolute > 0 ? "good" : "bad"}`}>
                {tokenSavings.absolute > 0 ? "−" : "+"}
                {fmtTokens(Math.abs(tokenSavings.absolute))}
                {" "}
                <span className="lvr-savings-pct">
                  ({tokenSavings.absolute > 0 ? "−" : "+"}{Math.abs(tokenSavings.pct * 100).toFixed(0)}%)
                </span>
              </span>
            </span>
          </div>
        )}
        {capFrac != null ? (
          <>
            <div className="lvr-board-progress">
              <div className="lvr-board-progress-fill" style={{ width: `${(capFrac * 100).toFixed(0)}%` }} />
            </div>
            <div className="lvr-board-progress-meta">
              {(capFrac * 100).toFixed(0)}% of {fmtUsdOrDash(costCap)} cap
              {burn != null && ` · burn ${fmtUsdOrDash(burn)}/iter`}
            </div>
          </>
        ) : (
          <div className="lvr-board-progress-meta">
            {DASH} of {fmtUsdOrDash(costCap)} cap
          </div>
        )}
      </div>

      <div className="lvr-board-card">
        <div className="lvr-board-label">speed</div>
        <div className="lvr-board-row">
          <span className="k">p50</span>
          <span className="v">{fmtMsOrDash(data.latency_ms_p50)}</span>
        </div>
        <div className="lvr-board-row">
          <span className="k">p95</span>
          <span className="v">{fmtMsOrDash(data.latency_ms_p95)}</span>
        </div>
        <div className="lvr-board-row">
          <span className="k">turns avg</span>
          <span className="v">{fmtTurnsOrDash(data.optimized_turns_avg ?? data.turns_avg)}</span>
        </div>
        {turnSavings && (
          <div className="lvr-board-row lvr-board-savings-row">
            <span className="k">saved</span>
            <span className="v">
              <span className={`lvr-savings ${turnSavings.absolute > 0 ? "good" : "bad"}`}>
                {turnSavings.absolute > 0 ? "−" : "+"}
                {Math.abs(turnSavings.absolute).toFixed(1)}
                {" "}
                <span className="lvr-savings-pct">
                  ({turnSavings.absolute > 0 ? "−" : "+"}{Math.abs(turnSavings.pct * 100).toFixed(0)}%)
                </span>
              </span>
            </span>
          </div>
        )}
      </div>

      {/* New: agentic-selector telemetry — only renders if backend exposes the fields */}
      {(data.n_iters != null || data.selector_steps_total != null) && (
        <div className="lvr-board-card lvr-board-card-research">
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
