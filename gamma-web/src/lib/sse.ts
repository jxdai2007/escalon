// SSE hook for /api/loops/:id/events.
// Auto-reconnect with cursor (sequence_id) so we don't lose events.
// Cleans up EventSource on unmount.

import { useEffect, useRef } from "react";
import type { LoopEvent } from "./types";

export function useLoopEvents(
  loopId: string | null | undefined,
  onEvent: (ev: LoopEvent) => void,
  sinceSeq?: number,
) {
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const seqRef = useRef<number>(sinceSeq ?? -1);

  useEffect(() => {
    if (!loopId) return;
    let stopped = false;
    let es: EventSource | null = null;

    const open = () => {
      if (stopped) return;
      const url =
        seqRef.current >= 0
          ? `/api/loops/${loopId}/events?since_seq=${seqRef.current}`
          : `/api/loops/${loopId}/events`;
      es = new EventSource(url);
      es.onmessage = (msg) => {
        try {
          const parsed = JSON.parse(msg.data) as LoopEvent;
          if (parsed.sequence_id != null) {
            if (parsed.sequence_id <= seqRef.current) return; // dedupe
            seqRef.current = parsed.sequence_id;
          }
          onEventRef.current(parsed);
        } catch {
          /* ignore malformed */
        }
      };
      es.onerror = () => {
        es?.close();
        if (!stopped) setTimeout(open, 1500); // reconnect with cursor
      };
    };

    open();

    return () => {
      stopped = true;
      es?.close();
    };
  }, [loopId]);
}
