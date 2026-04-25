// Visual primitives — ported from prototype shell.jsx.

import type { LoopStatus } from "@/lib/types";

interface CubeCProps { size?: number }
export function CubeC({ size = 28 }: CubeCProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none">
      <defs>
        <linearGradient id="cubec-top-app" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#9fb3f2"/>
          <stop offset="100%" stopColor="#4b69d6"/>
        </linearGradient>
        <linearGradient id="cubec-left-app" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1a2540"/>
          <stop offset="100%" stopColor="#0a0e1a"/>
        </linearGradient>
        <linearGradient id="cubec-right-app" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#2a3d8a"/>
          <stop offset="100%" stopColor="#162250"/>
        </linearGradient>
      </defs>
      <path d="M16 3 L28 9 L16 15 L4 9 Z" fill="url(#cubec-top-app)"/>
      <path d="M4 9 L16 15 L16 29 L4 23 Z" fill="url(#cubec-left-app)"/>
      <path d="M28 9 L16 15 L16 29 L28 23 Z" fill="url(#cubec-right-app)"/>
      <path d="M16 3 L28 9 L16 15 L4 9 Z" fill="none" stroke="#5ecfb1" strokeWidth="0.4" opacity="0.5"/>
      <text x="16" y="11" textAnchor="middle" fontFamily="IBM Plex Sans Condensed" fontSize="7" fill="#06112a" fontWeight="700">γ</text>
    </svg>
  );
}

interface StatusDotProps { status?: LoopStatus | string }
export function StatusDot({ status = "halted" }: StatusDotProps) {
  return <span className={`status-dot ${status}`}/>;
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

export function Kbd({ children }: { children: React.ReactNode }) {
  return <span className="kbd">{children}</span>;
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
    <svg width={w} height={h} className="sparkline">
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
