import { describe, it, expect } from "vitest";
import { derivePhase } from "./runs-phase";

describe("derivePhase", () => {
  it("bakeoff_running when bakeoff is running and no loop", () => {
    expect(derivePhase({ status: "running" } as any, null)).toBe("bakeoff_running");
    expect(derivePhase({ status: "proposing" } as any, null)).toBe("bakeoff_running");
    expect(derivePhase({ status: "ready" } as any, null)).toBe("bakeoff_running");
  });

  it("bakeoff_done when bakeoff complete and no loop yet", () => {
    expect(derivePhase({ status: "complete" } as any, null)).toBe("bakeoff_done");
  });

  it("loop_running when loop is in flight, regardless of bakeoff", () => {
    expect(derivePhase({ status: "complete" } as any, { status: "running" } as any)).toBe("loop_running");
    expect(derivePhase({ status: "complete" } as any, { status: "plateau" } as any)).toBe("loop_running");
  });

  it("loop_done when loop terminal (halted/error treated as halted, not done)", () => {
    expect(derivePhase({ status: "complete" } as any, { status: "halted" } as any)).toBe("halted");
    expect(derivePhase({ status: "complete" } as any, { status: "error" } as any)).toBe("halted");
  });

  it("halted when bakeoff halted at any point", () => {
    expect(derivePhase({ status: "halted" } as any, null)).toBe("halted");
    expect(derivePhase({ status: "halted" } as any, { status: "running" } as any)).toBe("halted");
  });

  it("treats bakeoff error as halted", () => {
    expect(derivePhase({ status: "error" } as any, null)).toBe("halted");
  });
});
