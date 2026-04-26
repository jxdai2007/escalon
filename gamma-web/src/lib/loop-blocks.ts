// useLoopBlocks — fetches the dynamic block id list for a loop.
// Cached per-mount; no SWR dependency. Loops don't change blocks mid-run, so
// this is fetched once on mount and reused.

import { useEffect, useState } from "react";
import { api } from "./api";
import type { LoopBlock } from "./types";

const FALLBACK: LoopBlock[] = [
  { id: "planner" },
  { id: "coder" },
  { id: "tester" },
  { id: "captioner" },
  { id: "react_agent" },
];

export function useLoopBlocks(loopId: string | null | undefined): {
  blocks: LoopBlock[];
  loading: boolean;
  error: string | null;
} {
  const [blocks, setBlocks] = useState<LoopBlock[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loopId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api.getBlocks(loopId)
      .then((res) => {
        if (cancelled) return;
        if (res.blocks.length === 0) {
          // Reference-agent loops persisted before the dynamic spec — fall
          // back to the legacy hardcoded list so old loops still render
          // sensible chips.
          setBlocks(FALLBACK);
        } else {
          setBlocks(res.blocks);
        }
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setBlocks(FALLBACK);
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId]);

  return { blocks, loading, error };
}
