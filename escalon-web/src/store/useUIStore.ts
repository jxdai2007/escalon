// Zustand store — transient UI state ONLY.
// Server data (loops, trees, events) lives in react-query / SSE.
// We hold: route-aware UI fragments, toast queue, and a "recent loop ids"
// list for the sidebar that survives navigation.

import { create } from "zustand";

export type ToastKind = "info" | "success" | "error";
export interface Toast {
  id: number;
  text: string;
  kind: ToastKind;
}

interface UIState {
  toast: Toast | null;
  showToast: (text: string, kind?: ToastKind) => void;
  dismissToast: () => void;

  // recently visited loop ids — keep last 5, most recent first
  recentLoopIds: string[];
  pushRecentLoop: (id: string) => void;
}

let toastSeq = 0;
let toastTimer: ReturnType<typeof setTimeout> | null = null;

export const useUIStore = create<UIState>((set, get) => ({
  toast: null,

  showToast(text, kind = "info") {
    if (toastTimer) clearTimeout(toastTimer);
    const id = ++toastSeq;
    set({ toast: { id, text, kind } });
    toastTimer = setTimeout(() => {
      if (get().toast?.id === id) set({ toast: null });
    }, 3200);
  },

  dismissToast() {
    if (toastTimer) clearTimeout(toastTimer);
    set({ toast: null });
  },

  recentLoopIds: [],
  pushRecentLoop(id) {
    set((s) => ({
      recentLoopIds: [id, ...s.recentLoopIds.filter((x) => x !== id)].slice(0, 5),
    }));
  },
}));
