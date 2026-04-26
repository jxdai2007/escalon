type InferStage = "parse" | "synthesise" | "score" | "done" | "error";

interface Props {
  stage: InferStage;
  error?: string | null;
  onRetry: () => void;
  onContinue: () => void;
}

const STAGES: { key: "parse" | "synthesise" | "score"; label: string; blurb: string }[] = [
  { key: "parse", label: "parse", blurb: "reading the source material" },
  { key: "synthesise", label: "synthesise", blurb: "drafting the rubric shape" },
  { key: "score", label: "score", blurb: "seeding anchors and weights" },
];

function stageState(stage: InferStage, key: (typeof STAGES)[number]["key"]) {
  if (stage === "error") return "error";
  if (stage === "done") return "done";
  const order = ["parse", "synthesise", "score"] as const;
  const current = order.indexOf(stage);
  const target = order.indexOf(key);
  if (target < current) return "done";
  if (target === current) return "active";
  return "pending";
}

export function InferLoadingRail({ stage, error, onRetry, onContinue }: Props) {
  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>{stage === "error" ? "rubric inference stalled" : "building your rubric"}</h2>
        <p>
          {stage === "error"
            ? "the wizard can retry inference or keep going with the default rubric."
            : "we are turning your input into a draft rubric and calibration anchors."}
        </p>
      </div>
      <div className="wizard-card-body">
        <div style={{ display: "grid", gap: 14 }}>
          {STAGES.map((item) => {
            const status = stageState(stage, item.key);
            const borderColor =
              status === "active"
                ? "var(--color-mint)"
                : status === "done"
                  ? "rgba(94,207,177,0.4)"
                  : status === "error"
                    ? "var(--color-status-rejected)"
                    : "var(--color-border)";
            const background =
              status === "active"
                ? "rgba(94,207,177,0.08)"
                : status === "done"
                  ? "rgba(94,207,177,0.04)"
                  : status === "error"
                    ? "rgba(255,107,107,0.06)"
                    : "transparent";
            const label =
              status === "done" ? "done" : status === "active" ? "working" : status === "error" ? "blocked" : "queued";

            return (
              <div
                key={item.key}
                style={{
                  display: "grid",
                  gridTemplateColumns: "28px minmax(0, 1fr) auto",
                  gap: 12,
                  alignItems: "center",
                  padding: "12px 14px",
                  border: `1px solid ${borderColor}`,
                  borderRadius: 8,
                  background,
                }}
              >
                <div
                  style={{
                    width: 28,
                    height: 28,
                    borderRadius: 999,
                    border: `1px solid ${borderColor}`,
                    display: "grid",
                    placeItems: "center",
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    color: status === "pending" ? "var(--color-text-muted)" : "var(--color-text-primary)",
                  }}
                >
                  {status === "done" ? "✓" : item.key.slice(0, 1)}
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, textTransform: "uppercase", letterSpacing: "0.06em" }}>
                    {item.label}
                  </div>
                  <div style={{ marginTop: 4, fontSize: 12, color: "var(--color-text-muted)" }}>{item.blurb}</div>
                </div>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)", textTransform: "uppercase" }}>
                  {label}
                </div>
              </div>
            );
          })}
        </div>

        {stage === "error" ? (
          <div style={{ display: "grid", gap: 12 }}>
            <p className="error" style={{ margin: 0 }}>
              {error || "inference failed"}
            </p>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button type="button" className="btn-primary" onClick={onRetry}>
                retry inference
              </button>
              <button type="button" className="btn-ghost" onClick={onContinue}>
                continue with default
              </button>
            </div>
          </div>
        ) : (
          <p className="muted" style={{ margin: 0 }}>
            {stage === "done" ? "rubric ready." : "this usually takes a few seconds."}
          </p>
        )}
      </div>
    </div>
  );
}
