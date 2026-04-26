import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fmtTokens, fmtUsd, fmtMs, fmtScore } from "./MetricsBanner.format";

interface MetricsBannerProps {
  loopId: string;
}

export function MetricsBanner({ loopId }: MetricsBannerProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["loop-metrics", loopId],
    queryFn: () => api.getLoopMetrics(loopId),
    refetchInterval: 5_000,
  });

  if (isLoading || !data) {
    return <div className="metrics-banner metrics-banner-loading" />;
  }

  const totalTokens = data.tokens_in_total + data.tokens_out_total;
  const scoreRange =
    data.score_ci_low > 0 || data.score_ci_high > 0
      ? `${fmtScore(data.score_ci_low)}–${fmtScore(data.score_ci_high)}`
      : "—";

  return (
    <div className="metrics-banner">
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">tokens</span>
        <span className="metrics-banner-value">{fmtTokens(totalTokens)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">cost</span>
        <span className="metrics-banner-value">{fmtUsd(data.cost_usd)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">p50</span>
        <span className="metrics-banner-value">{fmtMs(data.latency_ms_p50)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">p95</span>
        <span className="metrics-banner-value">{fmtMs(data.latency_ms_p95)}</span>
      </div>
      <div className="metrics-banner-atom">
        <span className="metrics-banner-label">score 95% CI</span>
        <span className="metrics-banner-value">{scoreRange}</span>
      </div>
    </div>
  );
}
