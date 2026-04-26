// Shared time formatters.

/** "5s ago", "12m ago", "3h ago", "2026-04-25" — for table cells. */
export function relTime(iso?: string | number): string {
  if (!iso) return "—";
  const t = typeof iso === "number" ? iso : new Date(iso).getTime();
  if (!t) return "—";
  const diff = Math.round((Date.now() - t) / 1000);
  if (diff < 5) return "just now";
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  return new Date(t).toISOString().slice(0, 10);
}

/** Compact form for tight spaces: "5s", "12m", "3h", "2d". */
export function relTimeShort(iso?: string | number): string {
  if (!iso) return "—";
  const t = typeof iso === "number" ? iso : new Date(iso).getTime();
  if (!t) return "—";
  const diff = Math.round((Date.now() - t) / 1000);
  if (diff < 60) return `${diff}s`;
  if (diff < 3600) return `${Math.round(diff / 60)}m`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h`;
  return `${Math.round(diff / 86400)}d`;
}
