import type { ManualRow } from "../../lib/types";

export function parseInputRows(text: string): ManualRow[] {
  return text
    .split("\n")
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((input) => ({ input }));
}
