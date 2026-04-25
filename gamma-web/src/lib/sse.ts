import { useEffect, useRef } from "react";
import type { LoopEvent } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

/**
 * Subscribe to SSE event stream for a loop. Resumes from lastSeq on reconnect.
 * Returns cleanup function.
 */
export function subscribeLoopEvents(
  loopId: string,
  onEvent: (event: LoopEvent) => void,
  initialSince = 0,
): () => void {
  let es: EventSource | null = null;
  let lastSeq = initialSince;
  let stopped = false;
  let retryMs = 1000;

  function connect() {
    if (stopped) return;
    const url = `${BASE}/loops/${loopId}/events?since=${lastSeq}&replay_only=0`;
    es = new EventSource(url);

    es.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data) as LoopEvent & { sequence_id: number };
        lastSeq = Math.max(lastSeq, data.sequence_id);
        onEvent(data);
        retryMs = 1000;
      } catch (e) {
        console.warn("SSE parse error", e);
      }
    };

    es.onerror = () => {
      es?.close();
      es = null;
      if (stopped) return;
      setTimeout(connect, retryMs);
      retryMs = Math.min(retryMs * 2, 30_000);
    };
  }

  connect();

  return () => {
    stopped = true;
    es?.close();
  };
}

/** React hook wrapper around subscribeLoopEvents. */
export function useLoopEvents(
  loopId: string | null,
  onEvent: (event: LoopEvent) => void,
  initialSince = 0,
): void {
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => {
    if (!loopId) return;
    const cleanup = subscribeLoopEvents(
      loopId,
      (ev) => handlerRef.current(ev),
      initialSince,
    );
    return cleanup;
  }, [loopId, initialSince]);
}
