import React from "react";
import type { BakeoffTask } from "../../lib/bakeoff";

export function TaskReviewList({
  bakeoffId,
  tasks,
  onUpdate,
}: {
  bakeoffId: string;
  tasks: BakeoffTask[];
  onUpdate: (updates: { id: string; accepted?: boolean; ideal_output?: string }[]) => void;
}) {
  return (
    <div className="task-review-list">
      {tasks.map(t => (
        <div key={t.id} style={{ borderBottom: "1px solid var(--border)", padding: 8 }}>
          <label>
            <input type="checkbox" checked={t.accepted}
                   onChange={(e) => onUpdate([{ id: t.id, accepted: e.target.checked }])} />
            <strong>{t.title}</strong> <em>({t.task_type})</em>
            {t.ideal_output_source === "llm" && <span style={{ color: "orange" }}> · LLM ideal</span>}
          </label>
          <details>
            <summary>Input + ideal output</summary>
            <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{t.input}</pre>
            <textarea
              defaultValue={t.ideal_output ?? ""}
              onBlur={(e) => onUpdate([{ id: t.id, ideal_output: e.target.value }])}
              style={{ width: "100%", minHeight: 80 }}
            />
          </details>
        </div>
      ))}
    </div>
  );
}
