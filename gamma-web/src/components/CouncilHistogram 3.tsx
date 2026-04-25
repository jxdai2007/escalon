import React from "react";

type Seat = { model: string; persona: string; score: number; justification: string };
type CouncilMetadata = {
  n_returned: number;
  n_intended: number;
  mean: number;
  median: number;
  std: number;
  p10: number;
  p90: number;
  consensus: boolean;
  outliers: { model: string; persona: string; score: number; justification: string; delta_from_median: number }[];
  per_model_means: Record<string, number>;
  per_persona_means: Record<string, number>;
  seats: Seat[];
};

export function CouncilHistogram({ data }: { data: CouncilMetadata }) {
  const width = 480;
  const height = 140;
  const margin = { top: 16, right: 16, bottom: 28, left: 32 };
  const innerW = width - margin.left - margin.right;
  const innerH = height - margin.top - margin.bottom;

  const binCount = 20;
  const bins = new Array(binCount).fill(0);
  for (const s of data.seats) {
    const idx = Math.min(binCount - 1, Math.floor(s.score * binCount));
    bins[idx]++;
  }
  const maxBin = Math.max(...bins, 1);

  return (
    <div className="council-histogram">
      <div className="header">
        <span>Council ({data.n_returned}/{data.n_intended} seats)</span>
        <span>mean {data.mean.toFixed(2)} · median {data.median.toFixed(2)} · std {data.std.toFixed(2)}</span>
        <span className={data.consensus ? "consensus-yes" : "consensus-no"}>
          {data.consensus ? "consensus" : "split"}
        </span>
      </div>
      <svg width={width} height={height} role="img" aria-label="Council score distribution">
        <g transform={`translate(${margin.left},${margin.top})`}>
          {bins.map((count, i) => {
            const barW = innerW / binCount;
            const barH = (count / maxBin) * innerH;
            return (
              <rect
                key={i}
                x={i * barW}
                y={innerH - barH}
                width={barW - 1}
                height={barH}
                fill="var(--accent, #4a8)"
              />
            );
          })}
          <line
            x1={data.median * innerW}
            x2={data.median * innerW}
            y1={0}
            y2={innerH}
            stroke="var(--regression, #d33)"
            strokeWidth={2}
            strokeDasharray="4 2"
          />
          <text x={0} y={innerH + 18} fontSize={10} fill="var(--text-muted)">0.0</text>
          <text x={innerW - 18} y={innerH + 18} fontSize={10} fill="var(--text-muted)">1.0</text>
        </g>
      </svg>
      {data.outliers.length > 0 && (
        <div className="outliers">
          <strong>Outliers</strong>
          <ul>
            {data.outliers.map((o, i) => (
              <li key={i}>
                <code>{o.model}</code> ({o.persona}): {o.score.toFixed(2)} — {o.justification}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
