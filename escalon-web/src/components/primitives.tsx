// Visual primitives.

import { useEffect, useRef, useState } from "react";
import type { LoopStatus } from "@/lib/types";

interface AnimatedNumberProps {
  value: number;
  format?: (n: number) => string;
  duration?: number;
  className?: string;
}
// Roll-up tick for live numeric values. Eases from previous to new on change.
// Honors prefers-reduced-motion.
export function AnimatedNumber({
  value,
  format = (n: number) => n.toFixed(2),
  duration = 600,
  className,
}: AnimatedNumberProps) {
  const [display, setDisplay] = useState(value);
  const fromRef = useRef(value);
  const rafRef = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(value);
      fromRef.current = value;
      return;
    }
    const from = fromRef.current;
    if (from === value) return;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 4); // ease-out-quart
      const next = from + (value - from) * eased;
      setDisplay(next);
      if (t < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        fromRef.current = value;
      }
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [value, duration]);

  return <span className={className}>{format(display)}</span>;
}

interface CubeCProps { size?: number }
export function CubeC({ size = 28 }: CubeCProps) {
  // Escalon mark: three ascending bars (light → accent → bright).
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect x="2"  y="20" width="9"  height="10" fill="#dde4fb" />
      <rect x="11" y="11" width="9"  height="19" fill="#6e88e8" />
      <rect x="20" y="2"  width="10" height="28" fill="#4945ff" />
    </svg>
  );
}

interface StatusDotProps { status?: LoopStatus | string }
export function StatusDot({ status = "halted" }: StatusDotProps) {
  return <span className={`status-dot ${status}`} role="img" aria-label={`status: ${status}`}/>;
}

type PillVariant = "default" | "warn" | "muted" | "accent" | "mint";
interface PillProps {
  children: React.ReactNode;
  variant?: PillVariant;
  onClick?: () => void;
}
export function Pill({ children, variant = "default", onClick }: PillProps) {
  return (
    <span
      className={`pill${variant !== "default" ? " " + variant : ""}`}
      onClick={onClick}
      style={onClick ? { cursor: "pointer" } : undefined}
    >
      {children}
    </span>
  );
}

export function Kbd({ children, title }: { children: React.ReactNode; title?: string }) {
  return <span className="kbd" title={title}>{children}</span>;
}

interface HelpHintProps { term: string; def: string }
export function HelpHint({ term, def }: HelpHintProps) {
  return (
    <span
      className="help-hint"
      role="img"
      aria-label={`${term}: ${def}`}
      title={def}
      tabIndex={0}
    >?</span>
  );
}

interface SparklineProps {
  values: number[];
  w?: number;
  h?: number;
  stroke?: string;
}
export function Sparkline({ values, w = 80, h = 22, stroke = "var(--color-accent)" }: SparklineProps) {
  if (!values || values.length === 0) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const stepX = w / (values.length - 1 || 1);
  const points = values
    .map((v, i) => `${i * stepX},${h - ((v - min) / range) * (h - 4) - 2}`)
    .join(" ");
  const area = `0,${h} ${points} ${w},${h}`;
  return (
    <svg width={w} height={h} className="sparkline" aria-hidden="true">
      <polyline points={area} fill={stroke} fillOpacity="0.08" stroke="none"/>
      <polyline points={points} fill="none" stroke={stroke} strokeWidth="1.2" strokeLinejoin="round" strokeLinecap="round"/>
      <circle
        cx={(values.length - 1) * stepX}
        cy={h - ((values[values.length - 1] - min) / range) * (h - 4) - 2}
        r="1.6"
        fill={stroke}
      />
    </svg>
  );
}
