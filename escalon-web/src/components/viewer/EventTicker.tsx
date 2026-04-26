import { useMemo } from "react";
import type { LoopEvent } from "@/lib/types";

interface Props {
  events: LoopEvent[];
  /** Optional max number of rows to render (default 50). */
  limit?: number;
  /** Show the pulsing "live" header. Default true. */
  live?: boolean;
}

// Public for testing: empty-state copy depends on whether the run is still
// streaming or has already halted. For halted runs with no recorded events we
// say so explicitly instead of hinting that more will arrive.
export function emptyStateCopy(live: boolean): string {
  return live ? "waiting for first event…" : "no events recorded for this run";
}

const KIND_GLYPH: Record<string, { glyph: string; tone: "mint" | "rose" | "amber" | "accent" | "muted" }> = {
  variant_accepted:  { glyph: "●", tone: "mint" },
  variant_scored:    { glyph: "↑", tone: "mint" },
  variant_built:     { glyph: "○", tone: "muted" },
  variant_rejected:  { glyph: "✕", tone: "rose" },
  strategy_picked:   { glyph: "★", tone: "amber" },
  strategy_proposed: { glyph: "✚", tone: "amber" },
  iteration_start:   { glyph: "›", tone: "muted" },
  layer_advanced:    { glyph: "●", tone: "mint" },
  baseline_scored:   { glyph: "■", tone: "muted" },
  diagnosis_done:    { glyph: "◆", tone: "muted" },
  reflection_emitted:{ glyph: "✎", tone: "accent" },
  discovery_started: { glyph: "▷", tone: "accent" },
  discovery_finding: { glyph: "›", tone: "accent" },
  discovery_completed:{ glyph: "▶", tone: "accent" },
  rubric_evolved:    { glyph: "✦", tone: "mint" },
  selector_thought:    { glyph: "✎", tone: "muted" },
  step_budget_exceeded:{ glyph: "⚠", tone: "amber" },
};

function fmtTime(iso: string): string {
  return iso.slice(11, 19);
}

export function EventTicker({ events, limit = 50, live = true }: Props) {
  const rows = useMemo(
    () => events.slice(-limit).reverse(),
    [events, limit],
  );

  return (
    <div className="rail-section">
      <h4 className="title">
        event stream <span className="count">{events.length}</span>
      </h4>
      {live && <div className="lvr-et-live">live</div>}
      <div className="lvr-et" role="log" aria-live="polite">
        {rows.length === 0 && (
          <div className="lvr-et-empty">{emptyStateCopy(live)}</div>
        )}
        {rows.map((e) => {
          const meta = KIND_GLYPH[e.kind] ?? { glyph: "·", tone: "muted" as const };
          return (
            <div key={e.sequence_id} className="lvr-et-row">
              <span className="lvr-et-ts">{fmtTime(e.ts)}</span>
              <span className={`lvr-et-glyph ${meta.tone}`}>{meta.glyph}</span>
              <span className="lvr-et-kind">{e.kind}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
