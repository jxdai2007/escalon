import type { ReflectionNotePayload } from "@/lib/types";

interface Props {
  payload: ReflectionNotePayload;
}

export function ReflectionCard({ payload }: Props) {
  const delta = payload.last_delta;
  const deltaColor =
    delta > 0 ? "var(--color-mint)" :
    delta < 0 ? "var(--color-status-rejected)" :
    "var(--color-text-muted)";

  return (
    <div className="lvr-reflect">
      <div className="lvr-reflect-head">
        <span className="lvr-iter">{payload.iter_n}</span>
        <span className="lvr-delta" style={{ color: deltaColor }}>
          Δ {delta >= 0 ? "+" : ""}{delta.toFixed(2)}
        </span>
      </div>
      <div className="lvr-reflect-body">{payload.summary}</div>
      <div className="lvr-hypo">
        <strong>next hypothesis</strong>
        {payload.next_hypothesis}
      </div>
    </div>
  );
}
