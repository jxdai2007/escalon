// Research notes rail — renders D1 reflections + D2 discovery findings/proposals.
// Spec §4.10, §4.11. Reads from the live event stream passed down from LoopViewer.

import { Pill } from "../primitives";
import { SelectorThoughtCard } from "./research/SelectorThoughtCard";
import type {
  DiscoveryFindingPayload,
  LoopEvent,
  ReflectionNotePayload,
  SelectorThoughtPayload,
  StrategyProposalPayload,
} from "../../lib/types";

interface Props {
  events: LoopEvent[];
  /** True while the loop is still actively producing events. Drives empty-state copy. */
  live?: boolean;
}

// Empty-state copy varies based on whether more events could still arrive.
// Past completed runs say "for this run", live runs say "yet".
export function noteEmptyCopy(kind: "reflections" | "discoveries" | "proposals", live: boolean): string {
  const subject = kind === "reflections" ? "reflections"
    : kind === "discoveries" ? "discovery findings"
    : "proposals";
  return live ? `no ${subject} yet` : `no ${subject} for this run`;
}

interface DiscoveryGroup {
  query: string | null;
  startedTs: string;
  findings: DiscoveryFindingPayload[];
  completed: boolean;
}

export function ResearchNotesRail({ events, live = true }: Props) {
  const reflections: { ts: string; payload: ReflectionNotePayload }[] = [];
  const discoveryGroups: DiscoveryGroup[] = [];
  const proposals: { ts: string; payload: StrategyProposalPayload }[] = [];
  const thoughts: { ts: string; payload: SelectorThoughtPayload }[] = [];

  for (const e of events) {
    if (e.kind === "reflection_emitted") {
      reflections.push({ ts: e.ts, payload: e.data as unknown as ReflectionNotePayload });
    } else if (e.kind === "discovery_started") {
      discoveryGroups.push({
        query: (e.data as { query?: string }).query ?? null,
        startedTs: e.ts,
        findings: [],
        completed: false,
      });
    } else if (e.kind === "discovery_finding") {
      const last = discoveryGroups[discoveryGroups.length - 1];
      if (last) last.findings.push(e.data as unknown as DiscoveryFindingPayload);
    } else if (e.kind === "discovery_completed") {
      const last = discoveryGroups[discoveryGroups.length - 1];
      if (last) last.completed = true;
    } else if (e.kind === "strategy_proposed") {
      proposals.push({ ts: e.ts, payload: e.data as unknown as StrategyProposalPayload });
    } else if (e.kind === "selector_thought") {
      thoughts.push({ ts: e.ts, payload: e.data as unknown as SelectorThoughtPayload });
    }
  }

  // Newest first
  reflections.reverse();
  const groupsRev = [...discoveryGroups].reverse();
  proposals.reverse();
  thoughts.reverse();

  const muted: React.CSSProperties = {
    color: "var(--color-text-faint)",
    fontFamily: "var(--font-mono)",
    fontSize: 11,
  };

  return (
    <div className="rail-section">
      <h3 className="title">research notes <span className="count">{reflections.length + groupsRev.length + proposals.length + thoughts.length}</span></h3>

      {thoughts.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>SELECTOR THOUGHTS</div>
          {thoughts.map((t, i) => (
            <SelectorThoughtCard key={i} payload={t.payload} />
          ))}
        </div>
      )}

      <div style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>REFLECTIONS</div>
        {reflections.length === 0 ? (
          <div style={muted}>{noteEmptyCopy("reflections", live)}</div>
        ) : (
          reflections.map((r, i) => (
            <details key={i} style={{ marginBottom: 6 }}>
              <summary style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                <Pill variant="muted">iter {r.payload.iter_n}</Pill>
                {r.payload.plateau_pressure >= 1 && (
                  <Pill variant="warn">plateau {r.payload.plateau_pressure}</Pill>
                )}
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>
                  {r.payload.summary}
                </span>
              </summary>
              <div style={{ marginTop: 6, padding: "6px 10px", borderLeft: "2px solid var(--color-border)", fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.55 }}>
                <div><span style={{ color: "var(--color-text-faint)" }}>diagnosis</span>: {r.payload.diagnosis_root_cause}</div>
                <div><span style={{ color: "var(--color-text-faint)" }}>next</span>: {r.payload.next_hypothesis}</div>
                <div style={{ marginTop: 4, color: "var(--color-text-faint)", fontSize: 10 }}>{fmtTime(r.ts)}</div>
              </div>
            </details>
          ))
        )}
      </div>

      <div style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>DISCOVERIES</div>
        {groupsRev.length === 0 ? (
          <div style={muted}>{noteEmptyCopy("discoveries", live)}</div>
        ) : (
          groupsRev.map((g, i) => (
            <details key={i} style={{ marginBottom: 8 }} open={!g.completed}>
              <summary style={{ cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 11 }}>
                <Pill variant={g.completed ? "muted" : "accent"}>
                  {g.completed ? "done" : "searching…"}
                </Pill>{" "}
                <span style={{ color: "var(--color-text-secondary)" }}>{g.query ?? "(no query)"}</span>{" "}
                <span style={{ color: "var(--color-text-faint)" }}>· {g.findings.length} findings</span>
              </summary>
              <div style={{ marginTop: 6, paddingLeft: 10, borderLeft: "2px solid var(--color-border)" }}>
                {g.findings.map((f) => (
                  <div key={f.finding_id} style={{ marginBottom: 8 }}>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
                      <a href={f.source_url} target="_blank" rel="noopener noreferrer">{f.title}</a>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 2 }}>
                      <AuthorityBar score={f.authority_score} />
                      <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)" }}>
                        {f.authority_score.toFixed(2)}
                      </span>
                    </div>
                    {f.excerpt && (
                      <div style={{ fontSize: 10.5, color: "var(--color-text-muted)", marginTop: 2 }}>{f.excerpt}</div>
                    )}
                  </div>
                ))}
              </div>
            </details>
          ))
        )}
      </div>

      <div>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>PROPOSALS</div>
        {proposals.length === 0 ? (
          <div style={muted}>{noteEmptyCopy("proposals", live)}</div>
        ) : (
          proposals.map((p, i) => (
            <details key={i} style={{ marginBottom: 6 }}>
              <summary style={{ cursor: "pointer", display: "flex", gap: 6, alignItems: "center" }}>
                <Pill variant={p.payload.status === "auto_injected" ? "mint" : p.payload.status === "rejected" ? "warn" : "accent"}>
                  {p.payload.status}
                </Pill>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>{p.payload.name}</span>
                <span style={{ fontSize: 10, color: "var(--color-text-faint)" }}>
                  · {p.payload.estimated_effort} · {p.payload.authority_score.toFixed(2)}
                </span>
              </summary>
              <div style={{ marginTop: 6, padding: "6px 10px", borderLeft: "2px solid var(--color-border)", fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.55 }}>
                <div>{p.payload.description}</div>
                {p.payload.pseudocode && (
                  <pre style={{ marginTop: 6, fontSize: 10, color: "var(--color-text-secondary)", whiteSpace: "pre-wrap" }}>{p.payload.pseudocode}</pre>
                )}
                {p.payload.source_urls.length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    {p.payload.source_urls.map((u) => (
                      <a key={u} href={u} target="_blank" rel="noopener noreferrer" style={{ marginRight: 8, fontSize: 10 }}>{shortUrl(u)}</a>
                    ))}
                  </div>
                )}
              </div>
            </details>
          ))
        )}
      </div>
    </div>
  );
}

function AuthorityBar({ score }: { score: number }) {
  const clamped = Math.max(0, Math.min(1, score));
  return (
    <div style={{ width: 60, height: 4, background: "var(--color-border)", borderRadius: 2 }}>
      <div style={{
        width: `${clamped * 100}%`,
        height: "100%",
        background: clamped > 0.66 ? "var(--color-status-accepted)" : clamped > 0.33 ? "var(--color-accent)" : "var(--color-text-faint)",
        borderRadius: 2,
      }} />
    </div>
  );
}

function shortUrl(u: string): string {
  try {
    const url = new URL(u);
    return url.host + (url.pathname.length > 30 ? url.pathname.slice(0, 27) + "…" : url.pathname);
  } catch {
    return u.slice(0, 40);
  }
}

// fmtTime: compact MM:SS display for event timestamps.
// time.ts does not export this format; inlined here to match LoopViewer's local helper.
function fmtTime(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
}
