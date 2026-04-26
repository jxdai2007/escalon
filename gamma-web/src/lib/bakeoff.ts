import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { BakeoffCreateRequestV2, ExpandTasksRequest, ExpandTasksResponse } from "./types";

export type BakeoffStatus =
  "proposing" | "ready" | "running" | "complete" | "halted" | "error";

export type BakeoffTask = {
  id: string;
  title: string;
  task_type: string;
  input: string;
  ideal_output: string | null;
  ideal_output_source: "user" | "llm";
  rubric: { criteria: { name: string; description: string; weight: number }[] };
  source_files: string[];
  accepted: boolean;
};

export type BakeoffResult = {
  bakeoff_id: string;
  task_id: string;
  model: string;
  score: number;
  per_criterion: Record<string, number>;
  cost_usd: number;
  latency_ms: number;
  output: string;
  eval_metadata: Record<string, unknown>;
  completed_at: string;
};

export type Bakeoff = {
  id: string;
  created_at: string;
  completed_at: string | null;
  repo_url: string | null;
  repo_path: string | null;
  models: string[];
  evaluator: string | object;
  tasks: BakeoffTask[];
  status: BakeoffStatus;
  progress: { completed?: number; total?: number; errored?: number };
  error: string | null;
};

export async function createBakeoff(req: BakeoffCreateRequestV2): Promise<{ id: string; status: BakeoffStatus }> {
  const resp = await fetch("/api/bakeoffs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(`createBakeoff: ${resp.status} ${await resp.text()}`);
  return resp.json();
}

export async function runBakeoff(id: string): Promise<{ id: string; status: BakeoffStatus }> {
  const resp = await fetch(`/api/bakeoffs/${id}/run`, { method: "POST" });
  if (!resp.ok) throw new Error(`runBakeoff: ${resp.status} ${await resp.text()}`);
  return resp.json();
}

export async function expandTasks(req: ExpandTasksRequest): Promise<ExpandTasksResponse> {
  const resp = await fetch("/api/intake/expand-tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(`expandTasks: ${resp.status} ${await resp.text()}`);
  return resp.json();
}

export function useBakeoff(id: string | undefined) {
  return useQuery({
    queryKey: ["bakeoff", id],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${id}`);
      if (!resp.ok) throw new Error(`getBakeoff: ${resp.status}`);
      return resp.json() as Promise<Bakeoff>;
    },
    enabled: !!id,
    refetchInterval: (query) => {
      const data = query.state.data as Bakeoff | undefined;
      return data && (data.status === "proposing" || data.status === "running") ? 2000 : false;
    },
  });
}

export function useBakeoffMatrix(id: string | undefined) {
  return useQuery({
    queryKey: ["bakeoff-matrix", id],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${id}/matrix`);
      if (!resp.ok) throw new Error(`matrix: ${resp.status}`);
      const body = await resp.json();
      return body.results as BakeoffResult[];
    },
    enabled: !!id,
  });
}

export function usePatchTasks(bakeoffId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (tasks: { id: string; accepted?: boolean; ideal_output?: string }[]) => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/tasks`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tasks }),
      });
      if (!resp.ok) throw new Error(`patchTasks: ${resp.status}`);
      return resp.json();
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bakeoff", bakeoffId] }),
  });
}

export function useRunBakeoff(bakeoffId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/run`, { method: "POST" });
      if (!resp.ok) throw new Error(`run: ${resp.status}`);
      return resp.json();
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bakeoff", bakeoffId] }),
  });
}

export function useCell(bakeoffId: string, taskId: string | null, model: string | null) {
  return useQuery({
    queryKey: ["bakeoff-cell", bakeoffId, taskId, model],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/cell?task_id=${taskId}&model=${model}`);
      if (!resp.ok) throw new Error(`cell: ${resp.status}`);
      return resp.json() as Promise<BakeoffResult>;
    },
    enabled: !!taskId && !!model,
  });
}
