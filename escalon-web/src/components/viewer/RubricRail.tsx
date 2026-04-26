// Rubric rail — current criteria + drift bars + version history with diff.
// Spec §4.11.

import { useMemo, useState } from "react";
import { Pill } from "../primitives";
import { RubricDiff } from "./RubricDiff";
import { useRubricVersions } from "../../lib/rubric-versions";
import type { LoopEvent, RubricCriterion, RubricVersion } from "../../lib/types";

interface Props {
  loopId: string;
  events: LoopEvent[];
}

export function RubricRail({ loopId, events }: Props) {
  const { versions, loading } = useRubricVersions(loopId, events);
  const current: RubricVersion | null = versions.length > 0 ? versions[versions.length - 1] : null;

  const [compareWithIdx, setCompareWithIdx] = useState<number | null>(
    versions.length >= 2 ? versions.length - 2 : null,
  );

  // Sync the compare index when a new version arrives so the latest diff is shown.
  useMemo(() => {
    if (versions.length >= 2 && compareWithIdx === null) {
      setCompareWithIdx(versions.length - 2);
    }
  }, [versions.length, compareWithIdx]);

  if (loading) {
    return (
      <div className="rail-section">
        <h3 className="title">rubric <span className="count">…</span></h3>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>loading…</div>
      </div>
    );
  }

  if (!current) {
    return (
      <div className="rail-section">
        <h3 className="title">rubric <span className="count">0</span></h3>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>no rubric versions yet</div>
      </div>
    );
  }

  const drift = current.council_drift_summary ?? {};

  return (
    <div className="rail-section">
      <h3 className="title">
        rubric <span className="count">v{versions.length - 1}</span>{" "}
        <span style={{ fontSize: 10, color: "var(--color-text-faint)", marginLeft: 6 }}>
          {current.generated_from} · L{current.layer_introduced}
        </span>
      </h3>

      <div style={{ marginBottom: 12 }}>
        {current.criteria.map((c) => (
          <CriterionRow key={c.name} c={c} drift={drift[c.name]} />
        ))}
      </div>

      {versions.length >= 2 && (
        <details>
          <summary style={{ cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>
            history · {versions.length} versions
          </summary>
          <div style={{ marginTop: 8 }}>
            <select
              value={compareWithIdx ?? versions.length - 2}
              onChange={(e) => setCompareWithIdx(parseInt(e.target.value, 10))}
              style={{ marginBottom: 8, fontFamily: "var(--font-mono)", fontSize: 11 }}
            >
              {versions.slice(0, -1).map((v, i) => (
                <option key={v.id} value={i}>
                  compare with v{i} · {v.generated_from} · L{v.layer_introduced}
                </option>
              ))}
            </select>
            <RubricDiff
              before={versions[compareWithIdx ?? 0].criteria}
              after={current.criteria}
            />
          </div>
        </details>
      )}
    </div>
  );
}

function CriterionRow({ c, drift }: { c: RubricCriterion; drift: number | undefined }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 0", borderBottom: "1px solid var(--color-border)" }}>
      <div style={{ minWidth: 80, fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>{c.name}</div>
      <Pill variant="muted">w={c.weight.toFixed(2)}</Pill>
      <div style={{ flex: 1, fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.45 }}>{c.description}</div>
      {typeof drift === "number" && (
        <DriftBar drift={drift} />
      )}
    </div>
  );
}

function DriftBar({ drift }: { drift: number }) {
  const abs = Math.min(Math.abs(drift) / 1.5, 1); // saturate at Δ=1.5
  const variant = abs > 0.66 ? "warn" : abs > 0.33 ? "accent" : "muted";
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
      <Pill variant={variant}>Δ{drift >= 0 ? "+" : ""}{drift.toFixed(2)}</Pill>
      <div style={{ width: 40, height: 3, background: "var(--color-border)", borderRadius: 2 }}>
        <div style={{ width: `${abs * 100}%`, height: "100%", background: "var(--color-accent)", borderRadius: 2 }} />
      </div>
    </div>
  );
}
