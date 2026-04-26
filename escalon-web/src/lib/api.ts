// Tiny fetch wrapper around the backend at /api/*.
// Vite proxies /api → http://localhost:8000 in dev (see vite.config.ts).

import type {
  BakeoffCreateRequestV2,
  BakeoffResultRow,
  BakeoffStatus,
  BakeoffSummary,
  CalibrationItem,
  DatasetMatch,
  DirectiveSubmit,
  ExpandTasksRequest,
  ExpandTasksResponse,
  InferRubricRequest,
  InferRubricResponse,
  IntakeInferRequest,
  IntakeInferResponse,
  LineageNode,
  LoopBlock,
  LoopConfig,
  LoopEvent,
  LoopListEntry,
  LoopMetrics,
  LoopResult,
  LoopStatus,
  NodeDetail,
  ReferenceAgent,
  RubricCriterion,
  RubricVersion,
} from "./types";

export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

export async function http<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  let parsed: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = text;
    }
  }
  if (!res.ok) {
    const msg =
      (parsed && typeof parsed === "object" && "detail" in parsed
        ? String((parsed as { detail: unknown }).detail)
        : res.statusText) || `HTTP ${res.status}`;
    throw new ApiError(res.status, msg, parsed);
  }
  return parsed as T;
}

// Parse a Server-Sent Events response body into LoopEvent objects.
// Handles `data:` lines (concatenated by `\n` per spec when multiple in one
// event), ignores comments (`:`-prefixed) and other field names. Tolerates
// `\r\n` and `\n` line endings.
export function parseSseEvents(body: string): LoopEvent[] {
  const out: LoopEvent[] = [];
  // Normalise line endings then split on blank line (event delimiter).
  const blocks = body.replace(/\r\n/g, "\n").split(/\n\n+/);
  for (const block of blocks) {
    if (!block) continue;
    const dataLines: string[] = [];
    for (const rawLine of block.split("\n")) {
      const line = rawLine.startsWith("﻿") ? rawLine.slice(1) : rawLine;
      if (!line || line.startsWith(":")) continue;
      const colon = line.indexOf(":");
      const field = colon === -1 ? line : line.slice(0, colon);
      // Per spec: a single space after the colon is stripped.
      let value = colon === -1 ? "" : line.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "data") dataLines.push(value);
    }
    if (dataLines.length === 0) continue;
    const payload = dataLines.join("\n");
    try {
      const parsed = JSON.parse(payload) as LoopEvent;
      out.push(parsed);
    } catch {
      // Skip malformed event blocks rather than failing the whole load.
    }
  }
  return out;
}

export function buildInferRequest(req: IntakeInferRequest): IntakeInferRequest {
  // Trim user-supplied strings; convert empty arrays to null so the server can
  // treat "user provided no examples" identically to "field omitted".
  const trim = (s: string | null | undefined) => (s ?? "").trim();
  const cleanArr = (arr: string[] | null | undefined): string[] | null => {
    if (!arr) return null;
    const out = arr.map((s) => s.trim()).filter((s) => s.length > 0);
    return out.length > 0 ? out : null;
  };
  return {
    description: trim(req.description),
    values_text: trim(req.values_text) || null,
    good_examples: cleanArr(req.good_examples),
    bad_examples: cleanArr(req.bad_examples),
  };
}

function buildInferRubricRequest(req: InferRubricRequest): InferRubricRequest {
  const trim = (value: string | undefined) =>
    value === undefined ? undefined : value.trim();

  return {
    source: req.source,
    description: trim(req.description),
    values_text: trim(req.values_text),
    tasks: req.tasks,
    repo_url: trim(req.repo_url),
    repo_path: trim(req.repo_path),
  };
}

export interface ListLoopsArgs {
  limit?: number;
  status?: LoopStatus;
}

export const api = {
  // ── loops ──────────────────────────────────────────────
  listLoops(args: ListLoopsArgs = {}) {
    const params = new URLSearchParams();
    if (args.limit != null) params.set("limit", String(args.limit));
    if (args.status) params.set("status", args.status);
    const qs = params.toString();
    return http<{ loops: LoopListEntry[] }>(
      "GET",
      `/api/loops${qs ? `?${qs}` : ""}`,
    );
  },
  createLoop(cfg: LoopConfig) {
    return http<{ loop_id: string }>("POST", `/api/loops`, cfg);
  },
  startLoop(loopId: string) {
    return http<{ ok: true }>("POST", `/api/loops/${loopId}/start`);
  },
  getTree(loopId: string) {
    return http<{ loop_id: string; nodes: LineageNode[] }>(
      "GET",
      `/api/loops/${loopId}/tree`,
    );
  },
  getNode(loopId: string, nodeId: string) {
    return http<NodeDetail>("GET", `/api/loops/${loopId}/nodes/${nodeId}`);
  },
  getResult(loopId: string) {
    return http<LoopResult>("GET", `/api/loops/${loopId}/result`);
  },
  getLoopMetrics(loopId: string) {
    return http<LoopMetrics>("GET", `/api/loops/${loopId}/metrics`);
  },
  pause(loopId: string) {
    return http<{ ok: true }>("POST", `/api/loops/${loopId}/pause`);
  },
  resume(loopId: string) {
    return http<{ ok: true }>("POST", `/api/loops/${loopId}/resume`);
  },
  getLoop(loopId: string) {
    return http<LoopListEntry>("GET", `/api/loops/${loopId}`);
  },
  halt(loopId: string) {
    return http<{ ok: true }>("POST", `/api/loops/${loopId}/halt`);
  },
  submitDirective(loopId: string, d: DirectiveSubmit) {
    return http<{ ok: true; node_id?: string }>(
      "POST",
      `/api/loops/${loopId}/directive`,
      d,
    );
  },

  // ── catalog / discovery ────────────────────────────────
  listReferenceAgents() {
    return http<{ agents: ReferenceAgent[] }>("GET", `/api/reference-agents`);
  },
  matchDatasets(task: string) {
    return http<{ matches: DatasetMatch[] }>(
      "POST",
      `/api/datasets/match`,
      { task_description: task },
    );
  },

  // ── events (non-SSE fallback for paginated read) ───────
  // Backend serves /events as a Server-Sent Events stream that closes after
  // emitting the stored history (replay-only mode). For history loads (past
  // completed runs) we fetch the body and parse SSE wire-format manually.
  async listEvents(loopId: string, sinceSeq?: number): Promise<{ events: LoopEvent[] }> {
    const params = new URLSearchParams();
    if (sinceSeq != null) params.set("since_seq", String(sinceSeq));
    const qs = params.toString();
    const url = `/api/loops/${loopId}/events${qs ? `?${qs}` : ""}`;
    const res = await fetch(url, {
      headers: { Accept: "text/event-stream" },
    });
    if (!res.ok) {
      throw new ApiError(res.status, res.statusText || `HTTP ${res.status}`);
    }
    const text = await res.text();
    return { events: parseSseEvents(text) };
  },

  // ── intake (wizard inference) ──────────────────────────
  intake: {
    infer(req: IntakeInferRequest) {
      return http<IntakeInferResponse>("POST", `/api/intake/infer`, buildInferRequest(req));
    },
    inferRubricV2(req: InferRubricRequest) {
      return http<InferRubricResponse>(
        "POST",
        `/api/intake/infer-rubric-v2`,
        buildInferRubricRequest(req),
      );
    },
  },

  // ── viewer rails (P11) ─────────────────────────────────
  getBlocks(loopId: string) {
    return http<{ loop_id: string; blocks: LoopBlock[] }>(
      "GET",
      `/api/loops/${loopId}/blocks`,
    );
  },
  getRubricVersions(loopId: string) {
    return http<{ loop_id: string; versions: RubricVersion[] }>(
      "GET",
      `/api/loops/${loopId}/rubric/versions`,
    );
  },
  approveRubric(loopId: string, body?: { rubric?: { criteria: RubricCriterion[] }; rationale?: string }) {
    return http<{ ok: true; approved: true }>(
      "POST",
      `/api/loops/${loopId}/rubric/approve`,
      body ?? {},
    );
  },
  rejectRubric(loopId: string) {
    return http<{ ok: true; approved: false }>(
      "POST",
      `/api/loops/${loopId}/rubric/reject`,
    );
  },
  editRubric(
    loopId: string,
    body: { rubric: { criteria: RubricCriterion[] }; rationale?: string },
  ) {
    return http<{ ok: true; approved: true; new_version_id: string }>(
      "POST",
      `/api/loops/${loopId}/rubric/edit`,
      body,
    );
  },
  getCalibrationSet(loopId: string) {
    return http<{ loop_id: string; items: CalibrationItem[] }>(
      "GET",
      `/api/loops/${loopId}/calibration-set`,
    );
  },

  // ── bake-off ───────────────────────────────────────────
  getBakeoff(bakeoffId: string) {
    return http<BakeoffSummary>("GET", `/api/bakeoffs/${bakeoffId}`);
  },
  getBakeoffMatrix(bakeoffId: string) {
    return http<{ results: BakeoffResultRow[] }>("GET", `/api/bakeoffs/${bakeoffId}/matrix`);
  },
  getBakeoffCell(bakeoffId: string, taskId: string, model: string) {
    const qs = new URLSearchParams({ task_id: taskId, model }).toString();
    return http<BakeoffResultRow>("GET", `/api/bakeoffs/${bakeoffId}/cell?${qs}`);
  },
  createBakeoff(req: BakeoffCreateRequestV2) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs`, req);
  },
  runBakeoff(bakeoffId: string) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs/${bakeoffId}/run`);
  },
  haltBakeoff(bakeoffId: string) {
    return http<{ id: string; status: BakeoffStatus }>("POST", `/api/bakeoffs/${bakeoffId}/halt`);
  },
  patchBakeoffTasks(bakeoffId: string, tasks: { id: string; accepted?: boolean; ideal_output?: string }[]) {
    return http<{ ok: true }>("PATCH", `/api/bakeoffs/${bakeoffId}/tasks`, { tasks });
  },
  expandTasks(req: ExpandTasksRequest) {
    return http<ExpandTasksResponse>("POST", `/api/intake/expand-tasks`, req);
  },
  listLoopsByBakeoff(bakeoffId: string) {
    return http<{ loops: LoopListEntry[] }>("GET", `/api/loops?bakeoff_id=${encodeURIComponent(bakeoffId)}`);
  },

  // ── export ─────────────────────────────────────────────
  exportPythonUrl(loopId: string) {
    return `/api/loops/${loopId}/export.py`;
  },
  exportSpecUrl(loopId: string) {
    return `/api/loops/${loopId}/spec.json`;
  },
  fetchExportMcpConfig(loopId: string) {
    return http<Record<string, unknown>>("GET", `/api/loops/${loopId}/export.mcp.json`);
  },
  /**
   * POST /api/loops/{loopId}/export — returns the handoff zip as a Blob.
   * Filename comes from the Content-Disposition header (server picks
   * `escalon-<short_id>.zip`); falls back to `escalon-<loopId>.zip`.
   */
  async exportLoop(loopId: string): Promise<{ blob: Blob; filename: string }> {
    const res = await fetch(`/api/loops/${loopId}/export`, { method: "POST" });
    if (!res.ok) {
      const text = await res.text().catch(() => "");
      throw new ApiError(res.status, res.statusText || `HTTP ${res.status}`, text);
    }
    const cd = res.headers.get("content-disposition") ?? "";
    const m = /filename="?([^";]+)"?/i.exec(cd);
    const filename = m?.[1] ?? `escalon-${loopId.slice(0, 8)}.zip`;
    const blob = await res.blob();
    return { blob, filename };
  },
};
