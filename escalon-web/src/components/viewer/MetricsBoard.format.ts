/**
 * Pure helpers for MetricsBoard. Past-run aggregates often have legitimate
 * zeros for cost / tokens / latency when the backend hasn't populated those
 * columns on the lineage_nodes rows. We treat 0 as "missing" for those fields
 * (and render `—`) unless a fallback source provides a real value.
 *
 * Score / baseline / turns_avg are NOT covered here — zero is a legitimate
 * value for those.
 */

import { fmtMs, fmtTokens, fmtUsd } from "./MetricsBanner.format";

export const DASH = "—";

/** Pick the first defined non-zero value from candidates (in order). */
export function pickPositive(...candidates: Array<number | null | undefined>): number | null {
  for (const c of candidates) {
    if (c != null && c > 0) return c;
  }
  return null;
}

export function fmtUsdOrDash(value: number | null | undefined): string {
  if (value == null || value <= 0) return DASH;
  return fmtUsd(value);
}

export function fmtTokensOrDash(value: number | null | undefined): string {
  if (value == null || value <= 0) return DASH;
  return fmtTokens(value);
}

export function fmtMsOrDash(value: number | null | undefined): string {
  if (value == null || value <= 0) return DASH;
  return fmtMs(value);
}

export function fmtTurnsOrDash(value: number | null | undefined): string {
  if (value == null || value <= 0) return DASH;
  return value.toFixed(1);
}

/** Cap progress as a fraction (0..1). Returns null when cost is missing. */
export function capFraction(cost: number | null | undefined, cap: number): number | null {
  if (cost == null || cost <= 0 || cap <= 0) return null;
  return Math.min(1, cost / cap);
}

/** Burn per iter, only when both cost and iters are positive. */
export function burnPerIter(cost: number | null | undefined, iters: number | null | undefined): number | null {
  if (cost == null || cost <= 0 || iters == null || iters <= 0) return null;
  return cost / iters;
}
