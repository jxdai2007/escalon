import { useEffect, useRef, useState } from "react";
import type { EventKind, LoopEvent } from "../lib/types";

interface EventLogProps {
  events: LoopEvent[];
}

const KIND_COLOR: Partial<Record<EventKind, string>> = {
  variant_accepted: "text-[color:var(--color-status-accepted)]",
  variant_rejected: "text-[color:var(--color-status-rejected)]",
  variant_build_failed: "text-[color:var(--color-status-rejected)]",
  regression_detected: "text-[color:var(--color-regression)]",
  evaluator_degraded: "text-[color:var(--color-regression)]",
  user_directive: "text-[color:var(--color-status-user)]",
  layer_advanced: "text-accent",
  loop_paused: "text-text-muted",
};

export function EventLog({ events }: EventLogProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [autoscroll, setAutoscroll] = useState(true);

  useEffect(() => {
    if (autoscroll && ref.current) {
      ref.current.scrollTop = ref.current.scrollHeight;
    }
  }, [events, autoscroll]);

  if (events.length === 0) {
    return (
      <p className="font-mono text-xs text-text-muted">waiting for events…</p>
    );
  }

  return (
    <div
      ref={ref}
      onScroll={(e) => {
        const el = e.currentTarget;
        setAutoscroll(el.scrollHeight - el.scrollTop - el.clientHeight < 24);
      }}
      className="font-mono text-xs overflow-auto max-h-[40vh] pr-1"
    >
      {events.slice(-200).map((e) => (
        <div
          key={e.sequence_id}
          className="py-0.5 whitespace-nowrap leading-snug"
        >
          <span className="text-text-muted">{e.ts.slice(11, 19)}</span>{" "}
          <span className={KIND_COLOR[e.kind] ?? "text-text-secondary"}>
            {e.kind}
          </span>
          <span className="text-text-muted">{summarize(e)}</span>
        </div>
      ))}
    </div>
  );
}

function summarize(e: LoopEvent): string {
  const d = e.data as Record<string, unknown>;
  const pick = <T,>(k: string) => d[k] as T | undefined;
  switch (e.kind) {
    case "baseline_scored":
      return ` score=${fmt(pick<number>("score"))}`;
    case "variant_scored":
      return ` ${pick<string>("variant_id") ?? ""} score=${fmt(pick<number>("score"))}`;
    case "variant_accepted": {
      const delta = pick<number>("delta") ?? 0;
      return ` ${pick<string>("variant_id") ?? ""} ${delta >= 0 ? "+" : ""}${fmt(delta)}`;
    }
    case "variant_rejected":
      return ` ${pick<string>("variant_id") ?? ""} ${pick<string>("reason") ?? ""}`;
    case "strategy_picked":
      return ` ${pick<string>("strategy") ?? ""}`;
    case "regression_detected":
      return ` ${pick<string>("reason") ?? ""}`;
    case "user_directive":
      return ` ${pick<string>("kind") ?? ""}`;
    default:
      return "";
  }
}

function fmt(n: number | undefined): string {
  return typeof n === "number" ? n.toFixed(2) : "—";
}
