import type { SimMetaPeriods } from "@/lib/sim-data";

interface Props {
  layerCount: number;
  columnX: number;
  columnGap: number;
  meta: SimMetaPeriods;
}

function layerToX(layer: number, columnX: number, columnGap: number): number {
  return columnX + layer * columnGap;
}

function midX(_fromLayer: number, toLayer: number, columnX: number, columnGap: number): number {
  return layerToX(toLayer, columnX, columnGap) + columnGap / 2;
}

export function MetaStateBar({ layerCount, columnX, columnGap, meta }: Props) {
  const totalWidth = columnX + layerCount * columnGap + columnGap / 2;
  const startX = columnX - columnGap / 2;
  const endX = layerToX(layerCount - 1, columnX, columnGap) + columnGap / 2;

  return (
    <svg
      className="lvr-meta"
      width={totalWidth}
      height={80}
      viewBox={`0 0 ${totalWidth} 80`}
    >
      <text className="lvr-meta-row-name" x="22" y="22">eval</text>
      <text className="lvr-meta-row-name" x="22" y="46">rubric</text>
      <text className="lvr-meta-row-name" x="22" y="70">flags</text>

      {meta.evaluator.map((seg, i) => {
        const x0 = i === 0
          ? startX + 20
          : midX(meta.evaluator[i - 1].from_layer, meta.evaluator[i - 1].to_layer, columnX, columnGap);
        const x1 = i === meta.evaluator.length - 1
          ? endX
          : midX(seg.from_layer, seg.to_layer, columnX, columnGap);
        const w = x1 - x0;
        return (
          <g key={`ev-${i}`}>
            <rect className={`lvr-seg lvr-seg-eval-${seg.kind}`} x={x0} y={8} width={w} height={20} rx={2} />
            <text className={`lvr-seg-label ${seg.kind}`} x={x0 + 16} y={22}>{seg.label}</text>
          </g>
        );
      })}

      {meta.rubric.map((seg, i) => {
        const x0 = i === 0
          ? startX + 20
          : midX(meta.rubric[i - 1].from_layer, meta.rubric[i - 1].to_layer, columnX, columnGap);
        const x1 = i === meta.rubric.length - 1
          ? endX
          : midX(seg.from_layer, seg.to_layer, columnX, columnGap);
        const w = x1 - x0;
        return (
          <g key={`rb-${i}`}>
            <rect className={`lvr-seg lvr-seg-rubric-${seg.version}`} x={x0} y={32} width={w} height={20} rx={2} />
            <text className={`lvr-seg-label ${seg.version}`} x={x0 + 16} y={46}>{seg.label}</text>
          </g>
        );
      })}

      {meta.flags.map((flag) => {
        const x = layerToX(flag.layer, columnX, columnGap) - 50;
        return (
          <g key={`flag-${flag.layer}`}>
            <rect className="lvr-flag-bg" x={x} y={56} width={100} height={20} rx={2} />
            <text className="lvr-flag-text" x={x + 14} y={70}>⚑ {flag.label}</text>
          </g>
        );
      })}
    </svg>
  );
}
