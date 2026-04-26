// Shows the calibration items the council judge consumed when scoring this node.
// Triggered from NodeDetailPanel. Spec §4.11.

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../../lib/api";
import type { CalibrationItem } from "../../lib/types";

interface Props {
  loopId: string;
  anchorIndices: number[];
  onClose: () => void;
}

export function CalibrationAnchorPopover({ loopId, anchorIndices, onClose }: Props) {
  const [items, setItems] = useState<CalibrationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.getCalibrationSet(loopId)
      .then((res) => {
        if (cancelled) return;
        setItems(res.items);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId]);

  const used = anchorIndices
    .map((i) => ({ idx: i, item: items[i] }))
    .filter((x) => x.item != null);

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="calib-popover-title"
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)",
        display: "flex", alignItems: "center", justifyContent: "center",
        zIndex: 110,
      }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div style={{
        background: "var(--color-bg-card)", border: "1px solid var(--color-border)",
        padding: "20px 24px", maxWidth: 640, maxHeight: "80vh", overflow: "auto",
      }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3 id="calib-popover-title" style={{ margin: 0, fontSize: 14 }}>
            calibration anchors used <span style={{ color: "var(--color-text-faint)", marginLeft: 6 }}>{used.length}/{anchorIndices.length}</span>
          </h3>
          <button onClick={onClose} aria-label="close">×</button>
        </div>

        {loading && <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>loading…</div>}
        {error && <div style={{ color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)", fontSize: 11 }}>{error}</div>}

        {!loading && !error && used.length === 0 && (
          <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>
            no anchors recorded
          </div>
        )}

        {used.map(({ idx, item }) => (
          <div key={idx} style={{ marginBottom: 12, padding: 10, border: "1px solid var(--color-border)" }}>
            <div style={{ fontSize: 10, color: "var(--color-text-faint)" }}>anchor #{idx}</div>
            <div style={{ marginTop: 4, fontFamily: "var(--font-mono)", fontSize: 11 }}>
              <div style={{ color: "var(--color-text-muted)" }}>INPUT</div>
              <div>{item.input}</div>
              <div style={{ color: "var(--color-text-muted)", marginTop: 6 }}>OUTPUT</div>
              <div>{item.output}</div>
              <div style={{ color: "var(--color-text-muted)", marginTop: 6 }}>SCORES</div>
              <div>{Object.entries(item.scores).map(([k, v]) => `${k}=${v}`).join(", ")}</div>
            </div>
          </div>
        ))}
      </div>
    </div>,
    document.body,
  );
}
