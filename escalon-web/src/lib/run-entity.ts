import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "./api.ts";
import { derivePhase, type Phase } from "./runs-phase.ts";
import type { BakeoffSummary, LoopListEntry } from "./types";

export interface Run {
  bakeoff_id: string;
  loop_id: string | null;
  phase: Phase;
  bakeoff: BakeoffSummary | null;
  loop: LoopListEntry | null;
}

const POLL_BAKEOFF_MS = 2_000;
const POLL_LOOP_MS = 5_000;

// ── Pure id-resolution helper (testable, no React) ────────────

export interface ResolveRunInput {
  urlId: string;
  bakeoff: { id: string; status: string } | null;
  loop: { id: string; bakeoff_id?: string | null; status: string } | null;
  bakeoffError: { kind: "not_found" | "error"; message?: string } | null;
  loopError: { kind: "not_found" | "error"; message?: string } | null;
}

export type ResolveRunIds =
  | { kind: "bakeoff"; bakeoff_id: string; loop_id: null }
  | { kind: "loop"; bakeoff_id: string | null; loop_id: string }
  | { kind: "not_found" }
  | { kind: "error"; message: string };

export function resolveRunIds(input: ResolveRunInput): ResolveRunIds {
  if (input.bakeoff) {
    return { kind: "bakeoff", bakeoff_id: input.bakeoff.id, loop_id: null };
  }
  if (input.bakeoffError && input.bakeoffError.kind !== "not_found") {
    return { kind: "error", message: input.bakeoffError.message ?? "bakeoff lookup failed" };
  }
  if (input.loop) {
    return { kind: "loop", bakeoff_id: input.loop.bakeoff_id ?? null, loop_id: input.loop.id };
  }
  if (input.loopError && input.loopError.kind === "not_found") {
    return { kind: "not_found" };
  }
  if (input.loopError) {
    return { kind: "error", message: input.loopError.message ?? "loop lookup failed" };
  }
  return { kind: "not_found" };
}

// ──────────────────────────────────────────────────────────────

export function useRun(urlId: string): Run & { isLoading: boolean; error: unknown } {
  const bakeoffQ = useQuery({
    queryKey: ["bakeoff", urlId],
    queryFn: () => api.getBakeoff(urlId),
    retry: (failureCount, err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return false;
      return failureCount < 2;
    },
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "running" || s === "proposing" ? POLL_BAKEOFF_MS : false;
    },
  });

  const bakeoffIs404 = bakeoffQ.error instanceof ApiError && bakeoffQ.error.status === 404;

  const loopFallbackQ = useQuery({
    queryKey: ["loop-by-id", urlId],
    queryFn: () => api.getLoop(urlId),
    enabled: bakeoffIs404,
    retry: false,
  });

  const ids = resolveRunIds({
    urlId,
    bakeoff: bakeoffQ.data ?? null,
    loop: loopFallbackQ.data ?? null,
    bakeoffError: bakeoffQ.error
      ? {
          kind: bakeoffIs404 ? "not_found" : "error",
          message: bakeoffQ.error instanceof Error ? bakeoffQ.error.message : String(bakeoffQ.error),
        }
      : null,
    loopError: loopFallbackQ.error
      ? {
          kind: loopFallbackQ.error instanceof ApiError && loopFallbackQ.error.status === 404 ? "not_found" : "error",
          message: loopFallbackQ.error instanceof Error ? loopFallbackQ.error.message : String(loopFallbackQ.error),
        }
      : null,
  });

  const canonicalBakeoffId = ids.kind === "bakeoff" ? ids.bakeoff_id
    : ids.kind === "loop" ? ids.bakeoff_id
    : null;

  const canonicalBakeoffQ = useQuery({
    queryKey: ["bakeoff", canonicalBakeoffId],
    queryFn: () => api.getBakeoff(canonicalBakeoffId!),
    enabled: !!canonicalBakeoffId && canonicalBakeoffId !== urlId,
  });

  const lookupLoop = (canonicalBakeoffQ.data ?? bakeoffQ.data)?.status === "complete";
  const loopQ = useQuery({
    queryKey: ["loops", "by-bakeoff", canonicalBakeoffId ?? urlId],
    queryFn: () => api.listLoopsByBakeoff(canonicalBakeoffId ?? urlId),
    enabled: lookupLoop,
    refetchInterval: (q) => {
      const top = q.state.data?.loops[0];
      return top && (top.status === "running" || top.status === "plateau") ? POLL_LOOP_MS : false;
    },
  });

  const bakeoff = canonicalBakeoffQ.data ?? bakeoffQ.data ?? null;
  const loop = loopQ.data?.loops[0] ?? loopFallbackQ.data ?? null;
  const phase: Phase = bakeoff
    ? derivePhase(bakeoff, loop)
    : ids.kind === "loop"
    ? "loop_done"
    : "bakeoff_running";

  return {
    bakeoff_id: canonicalBakeoffId ?? urlId,
    loop_id: loop?.id ?? null,
    phase,
    bakeoff,
    loop,
    isLoading: bakeoffQ.isLoading || (bakeoffIs404 && loopFallbackQ.isLoading),
    error:
      ids.kind === "error"
        ? new Error(ids.message)
        : ids.kind === "not_found" && !bakeoffQ.isLoading && !loopFallbackQ.isLoading
        ? new Error("run not found")
        : null,
  };
}
