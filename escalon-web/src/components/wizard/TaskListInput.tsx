import { useState } from "react";

import type { BakeoffTaskInput } from "../../lib/types";
import { parseTaskBlob } from "./TaskListInput.parser";

interface Props {
  initial: BakeoffTaskInput[];
  onChange: (tasks: BakeoffTaskInput[]) => void;
}

function tasksToText(rows: BakeoffTaskInput[]): string {
  return rows.map((r) => r.input).join("\n\n");
}

export default function TaskListInput({ initial, onChange }: Props) {
  const [text, setText] = useState(tasksToText(initial));

  function update(t: string) {
    setText(t);
    onChange(parseTaskBlob(t));
  }

  const parsed = parseTaskBlob(text);
  const tooFew = parsed.length < 2;

  return (
    <div className="field">
      <label className="field-label" htmlFor="task-list-input">
        tasks ({parsed.length})
      </label>
      <textarea
        id="task-list-input"
        className="textarea"
        rows={10}
        value={text}
        placeholder={
          "one task per blank-line-separated entry.\n" +
          "each entry is the literal prompt the agent will see.\n\n" +
          "Write a Python function that flattens a nested list\n\n" +
          "Summarize a Wikipedia article in 3 bullets\n\n" +
          "Generate a regex matching valid email addresses"
        }
        onChange={(e) => update(e.target.value)}
      />
      {tooFew && (
        <p className="wizard-helper" style={{ color: "#ffaa00" }}>
          recommend ≥2 tasks for a meaningful comparison.
        </p>
      )}
    </div>
  );
}
