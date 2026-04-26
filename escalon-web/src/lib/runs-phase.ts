import type { LoopStatus } from "./types";

export type BakeoffStatus =
  | "proposing"
  | "ready"
  | "running"
  | "complete"
  | "halted"
  | "error";

export type Phase =
  | "bakeoff_running"
  | "bakeoff_done"
  | "loop_running"
  | "loop_done"
  | "halted";

export interface BakeoffShape { status: BakeoffStatus }
export interface LoopShape { status: LoopStatus }

export function derivePhase(
  bakeoff: BakeoffShape,
  loop: LoopShape | null,
): Phase {
  if (bakeoff.status === "halted" || bakeoff.status === "error") return "halted";

  if (loop) {
    if (loop.status === "halted" || loop.status === "error") return "halted";
    if (loop.status === "running" || loop.status === "plateau") return "loop_running";
    return "loop_done";
  }

  if (bakeoff.status === "complete") return "bakeoff_done";
  return "bakeoff_running";
}
