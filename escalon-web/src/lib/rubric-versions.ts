// useRubricVersions — fetches + maintains rubric history.
// Refetches whenever a `rubric_evolved` event arrives in the live stream.

import { useEffect, useState } from "react";
import { api } from "./api";
import type { LoopEvent, RubricVersion } from "./types";

export function useRubricVersions(
  loopId: string | null | undefined,
  events: LoopEvent[],
): { versions: RubricVersion[]; loading: boolean; error: string | null } {
  const [versions, setVersions] = useState<RubricVersion[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Number of `rubric_evolved` events seen → trigger refetch when it grows.
  const evolvedCount = events.filter((e) => e.kind === "rubric_evolved").length;

  useEffect(() => {
    if (!loopId) return;
    let cancelled = false;
    setLoading(true);
    api.getRubricVersions(loopId)
      .then((res) => {
        if (cancelled) return;
        setVersions(res.versions);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId, evolvedCount]);

  return { versions, loading, error };
}
