import type { RubricCriterion } from "../../lib/types";

interface Props {
  before: RubricCriterion[];
  after: RubricCriterion[];
}

interface Row {
  name: string;
  before?: RubricCriterion;
  after?: RubricCriterion;
  status: "added" | "removed" | "modified" | "unchanged";
}

function buildRows(before: RubricCriterion[], after: RubricCriterion[]): Row[] {
  const beforeMap = new Map(before.map((c) => [c.name, c]));
  const afterMap = new Map(after.map((c) => [c.name, c]));
  const names = new Set([...beforeMap.keys(), ...afterMap.keys()]);
  const rows: Row[] = [];
  for (const n of names) {
    const b = beforeMap.get(n);
    const a = afterMap.get(n);
    let status: Row["status"];
    if (!b) status = "added";
    else if (!a) status = "removed";
    else if (b.description !== a.description || b.weight !== a.weight) status = "modified";
    else status = "unchanged";
    rows.push({ name: n, before: b, after: a, status });
  }
  // Stable-ish ordering: changed rows first, then unchanged
  rows.sort((x, y) => {
    const order = { added: 0, modified: 1, removed: 2, unchanged: 3 };
    return order[x.status] - order[y.status] || x.name.localeCompare(y.name);
  });
  return rows;
}

export function RubricDiff({ before, after }: Props) {
  const rows = buildRows(before, after);
  return (
    <div className="rubric-diff" style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
      {rows.map((r) => (
        <div key={r.name} style={{
          display: "grid",
          gridTemplateColumns: "100px 1fr 1fr",
          gap: 6,
          padding: "4px 0",
          borderBottom: "1px solid var(--color-border)",
        }}>
          <div style={{ color: statusColor(r.status), textTransform: "uppercase", fontSize: 10 }}>
            {r.name} {r.status !== "unchanged" && `· ${r.status}`}
          </div>
          <div style={{ color: "var(--color-text-muted)", textDecoration: r.status === "removed" ? "line-through" : "none" }}>
            {r.before
              ? `(${r.before.weight.toFixed(2)}) ${r.before.description}`
              : "—"}
          </div>
          <div style={{ color: r.status === "added" ? "var(--color-status-accepted)" : "var(--color-text-secondary)" }}>
            {r.after
              ? `(${r.after.weight.toFixed(2)}) ${r.after.description}`
              : "—"}
          </div>
        </div>
      ))}
    </div>
  );
}

function statusColor(s: Row["status"]): string {
  if (s === "added") return "var(--color-status-accepted)";
  if (s === "removed") return "var(--color-status-rejected)";
  if (s === "modified") return "var(--color-accent)";
  return "var(--color-text-faint)";
}
