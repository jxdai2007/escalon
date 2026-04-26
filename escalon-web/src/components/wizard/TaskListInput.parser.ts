import type { BakeoffTaskInput } from "../../lib/types";

const DEFAULT_RUBRIC = {
  criteria: [
    { name: "quality", description: "overall output quality", weight: 1.0 },
  ],
};

/**
 * Parse a blank-line-separated blob of task inputs into BakeoffTaskInput rows.
 * Each non-empty entry becomes one task with auto-generated title and the
 * default "quality" rubric. Used by T1.4 paste path.
 */
export function parseTaskBlob(text: string): BakeoffTaskInput[] {
  return text
    .split(/\n\s*\n/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((input, i) => ({
      id: `task-${i + 1}`,
      title: input.length > 60 ? input.slice(0, 57) + "..." : input,
      task_type: "creative",
      input,
      ideal_output: null,
      ideal_output_source: "user" as const,
      rubric: DEFAULT_RUBRIC,
      source_files: [],
      accepted: true,
    }));
}
