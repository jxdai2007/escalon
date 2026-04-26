import type { BakeoffTaskInput, RubricCriterion } from "../../lib/types";

export const DEFAULT_QUALITY_CRITERION_WITH_LEVELS: RubricCriterion = {
  name: "quality",
  description: "overall output quality",
  weight: 1.0,
  levels: [
    {
      score: 1,
      label: "broken",
      example: "output is empty, irrelevant, or fails the task entirely",
    },
    {
      score: 2,
      label: "weak",
      example: "addresses the task but with major flaws or omissions",
    },
    {
      score: 3,
      label: "acceptable",
      example: "meets the basic requirement; serviceable but unremarkable",
    },
    {
      score: 4,
      label: "strong",
      example: "addresses the task well with minor room to improve",
    },
    {
      score: 5,
      label: "exemplary",
      example: "outstanding, complete, no obvious flaws",
    },
  ],
};

const DEFAULT_RUBRIC = {
  criteria: [
    DEFAULT_QUALITY_CRITERION_WITH_LEVELS,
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
