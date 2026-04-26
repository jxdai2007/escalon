import { useQuery } from "@tanstack/react-query";
import { api } from "./api.ts";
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

export function useRun(bakeoffId: string): Run & { isLoading: boolean; error: unknown } {
  const bakeoffQ = useQuery({
    queryKey: ["bakeoff", bakeoffId],
    queryFn: () => api.getBakeoff(bakeoffId),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "running" || s === "proposing" ? POLL_BAKEOFF_MS : false;
    },
  });

  const lookupLoop = bakeoffQ.data?.status === "complete";
  const loopQ = useQuery({
    queryKey: ["loops", "by-bakeoff", bakeoffId],
    queryFn: () => api.listLoopsByBakeoff(bakeoffId),
    enabled: lookupLoop,
    refetchInterval: (q) => {
      const top = q.state.data?.loops[0];
      return top && (top.status === "running" || top.status === "plateau") ? POLL_LOOP_MS : false;
    },
  });

  const bakeoff = bakeoffQ.data ?? null;
  const loop = loopQ.data?.loops[0] ?? null;
  const phase: Phase = bakeoff ? derivePhase(bakeoff, loop) : "bakeoff_running";

  return {
    bakeoff_id: bakeoffId,
    loop_id: loop?.id ?? null,
    phase,
    bakeoff,
    loop,
    isLoading: bakeoffQ.isLoading,
    error: bakeoffQ.error ?? loopQ.error ?? null,
  };
}
