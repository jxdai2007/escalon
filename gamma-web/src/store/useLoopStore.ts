import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { LoopConfig } from "../lib/types";

interface LoopStore {
  wizardDraft: Partial<LoopConfig>;
  setWizardDraft: (patch: Partial<LoopConfig>) => void;
  clearWizardDraft: () => void;

  selectedNodeId: string | null;
  setSelectedNodeId: (id: string | null) => void;

  eventCursors: Record<string, number>;
  setEventCursor: (loopId: string, seq: number) => void;
}

export const useLoopStore = create<LoopStore>()(
  persist(
    (set) => ({
      wizardDraft: {},
      setWizardDraft: (patch) =>
        set((s) => ({ wizardDraft: { ...s.wizardDraft, ...patch } })),
      clearWizardDraft: () => set({ wizardDraft: {} }),

      selectedNodeId: null,
      setSelectedNodeId: (id) => set({ selectedNodeId: id }),

      eventCursors: {},
      setEventCursor: (loopId, seq) =>
        set((s) => ({
          eventCursors: { ...s.eventCursors, [loopId]: seq },
        })),
    }),
    {
      name: "gamma-loop-store",
      partialize: (s) => ({
        wizardDraft: s.wizardDraft,
        eventCursors: s.eventCursors,
      }),
    },
  ),
);
