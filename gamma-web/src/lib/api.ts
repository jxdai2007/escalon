import type {
  DatasetMatch,
  LineageTree,
  LoopConfig,
  LoopListEntry,
  LoopStatus,
  NodeDetail,
  ReferenceAgent,
  UserDirective,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  listLoops: (params?: { limit?: number; status?: LoopStatus }) => {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.status) q.set("status", params.status);
    return req<{ loops: LoopListEntry[] }>(`/loops?${q}`);
  },

  createLoop: (cfg: LoopConfig) =>
    req<{ loop_id: string }>("/loops", {
      method: "POST",
      body: JSON.stringify(cfg),
    }),

  startLoop: (loopId: string) =>
    req<{ started: boolean; already_running: boolean }>(
      `/loops/${loopId}/start`,
      { method: "POST" },
    ),

  getTree: (loopId: string) =>
    req<LineageTree>(`/loops/${loopId}/tree`),

  getNode: (loopId: string, nodeId: string) =>
    req<NodeDetail>(`/loops/${loopId}/nodes/${nodeId}`),

  getResult: (loopId: string) =>
    req<{
      loop_id: string;
      halt_reason: string | null;
      halted_at: string | null;
      current_best: Record<string, unknown> | null;
    }>(`/loops/${loopId}/result`),

  pause: (loopId: string) =>
    req<{ paused: boolean }>(`/loops/${loopId}/pause`, { method: "POST" }),

  resume: (loopId: string) =>
    req<{ resumed: boolean }>(`/loops/${loopId}/resume`, { method: "POST" }),

  halt: (loopId: string) =>
    req<{ halted: boolean }>(`/loops/${loopId}/halt`, { method: "POST" }),

  submitDirective: (loopId: string, directive: UserDirective) =>
    req<{ accepted: boolean; queue_position: number }>(
      `/loops/${loopId}/directives`,
      { method: "POST", body: JSON.stringify(directive) },
    ),

  listReferenceAgents: () =>
    req<{ agents: ReferenceAgent[] }>("/reference-agents"),

  matchDatasets: (task: string) => {
    const q = new URLSearchParams({ task });
    return req<{ matches: DatasetMatch[] }>(`/datasets/match?${q}`);
  },
};
