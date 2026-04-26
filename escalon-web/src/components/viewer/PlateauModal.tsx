// Plateau modal — shown when a radical rubric proposal is pending user decision.
// Spec §4.10. Three actions: approve / reject / edit.

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pill } from "../primitives";
import { RubricDiff } from "./RubricDiff";
import { api } from "../../lib/api";
import type { LoopEvent, RubricCriterion, RubricPendingPayload } from "../../lib/types";

interface Props {
  loopId: string;
  events: LoopEvent[];
  currentRubric: RubricCriterion[]; // from latest version
  onClosed?: () => void;
}

interface PendingState {
  proposed: RubricCriterion[];
  rationale?: string;
  trigger?: string;
  pendingSeq: number;
}

function findPending(events: LoopEvent[]): PendingState | null {
  // Walk forward in chronological order (events prop is newest-first, so reverse).
  // Remember the latest pending; clear it if a resolving event arrives after it.
  let pending: PendingState | null = null;
  for (const e of [...events].reverse()) {
    if (e.kind === "rubric_evolution_pending") {
      const p = e.data as unknown as RubricPendingPayload;
      if (p?.proposed_rubric?.criteria?.length) {
        pending = {
          proposed: p.proposed_rubric.criteria,
          rationale: p.rationale,
          trigger: p.trigger,
          pendingSeq: e.sequence_id,
        };
      }
    } else if (
      pending &&
      e.sequence_id > pending.pendingSeq &&
      (e.kind === "rubric_evolved" ||
        e.kind === "rubric_evolution_rejected" ||
        (e.kind === "loop_resumed" && typeof (e.data as { reason?: string }).reason === "string" && (e.data as { reason: string }).reason.startsWith("rubric_")))
    ) {
      pending = null;
    }
  }
  return pending;
}

export function PlateauModal({ loopId, events, currentRubric, onClosed }: Props) {
  const pending = useMemo(() => findPending(events), [events]);
  const [mode, setMode] = useState<"view" | "edit">("view");
  const [edited, setEdited] = useState<RubricCriterion[]>([]);
  const qc = useQueryClient();

  // Reset local edit state when a new proposal arrives.
  useEffect(() => {
    if (pending) {
      setMode("view");
      setEdited(pending.proposed.map((c) => ({ ...c })));
    }
  }, [pending?.pendingSeq]);

  const approveM = useMutation({
    mutationFn: () => api.approveRubric(loopId),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });
  const rejectM = useMutation({
    mutationFn: () => api.rejectRubric(loopId),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });
  const editM = useMutation({
    mutationFn: () => api.editRubric(loopId, { rubric: { criteria: edited } }),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });

  if (!pending) return null;

  const inFlight = approveM.isPending || rejectM.isPending || editM.isPending;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="plateau-modal-title"
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)",
        display: "flex", alignItems: "center", justifyContent: "center",
        zIndex: 100,
      }}
      onClick={(e) => { if (e.target === e.currentTarget) rejectM.mutate(); }}
    >
      <div style={{
        background: "var(--color-bg-card)", border: "1px solid var(--color-border)",
        padding: "24px 28px", maxWidth: 720, maxHeight: "80vh", overflow: "auto",
        borderRadius: 4, boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
          <Pill variant="warn">plateau</Pill>
          <h2 id="plateau-modal-title" style={{ margin: 0, fontSize: 16 }}>
            radical rubric proposal
          </h2>
        </div>

        {pending.rationale && (
          <div style={{ marginBottom: 12, fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-muted)", lineHeight: 1.55 }}>
            {pending.rationale}
          </div>
        )}

        {mode === "view" ? (
          <RubricDiff before={currentRubric} after={pending.proposed} />
        ) : (
          <RubricEditor edited={edited} setEdited={setEdited} />
        )}

        <div style={{ display: "flex", gap: 10, marginTop: 18, justifyContent: "flex-end" }}>
          {mode === "view" ? (
            <>
              <button className="btn-ghost" onClick={() => rejectM.mutate()} disabled={inFlight}>
                reject
              </button>
              <button className="btn-ghost" onClick={() => setMode("edit")} disabled={inFlight}>
                edit
              </button>
              <button className="btn-primary" onClick={() => approveM.mutate()} disabled={inFlight}>
                approve as-is
              </button>
            </>
          ) : (
            <>
              <button className="btn-ghost" onClick={() => setMode("view")} disabled={inFlight}>
                cancel edit
              </button>
              <button
                className="btn-primary"
                onClick={() => editM.mutate()}
                disabled={inFlight || edited.length === 0}
              >
                save + resume
              </button>
            </>
          )}
        </div>

        {(approveM.error || rejectM.error || editM.error) && (
          <div style={{ marginTop: 12, color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)", fontSize: 11 }}>
            {String((approveM.error || rejectM.error || editM.error) as Error)}
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}

function RubricEditor({
  edited, setEdited,
}: {
  edited: RubricCriterion[];
  setEdited: (n: RubricCriterion[]) => void;
}) {
  const update = (i: number, patch: Partial<RubricCriterion>) => {
    const next = edited.slice();
    next[i] = { ...next[i], ...patch };
    setEdited(next);
  };
  const remove = (i: number) => setEdited(edited.filter((_, j) => j !== i));
  const add = () =>
    setEdited([...edited, { name: "new_criterion", description: "", weight: 0.1 }]);

  return (
    <div>
      {edited.map((c, i) => (
        <div key={i} style={{ display: "grid", gridTemplateColumns: "120px 1fr 80px 32px", gap: 6, marginBottom: 6 }}>
          <input
            value={c.name}
            onChange={(e) => update(i, { name: e.target.value })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion name"
          />
          <input
            value={c.description}
            onChange={(e) => update(i, { description: e.target.value })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion description"
          />
          <input
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={c.weight}
            onChange={(e) => update(i, { weight: parseFloat(e.target.value) || 0 })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion weight"
          />
          <button onClick={() => remove(i)} aria-label="remove criterion" style={{ fontSize: 11 }}>×</button>
        </div>
      ))}
      <button onClick={add} className="btn-ghost" style={{ marginTop: 6, fontSize: 11 }}>+ add criterion</button>
    </div>
  );
}
