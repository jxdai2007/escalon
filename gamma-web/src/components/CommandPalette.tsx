import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { relTimeShort } from "@/lib/time";

type Action = {
  id: string;
  group: "navigate" | "loop" | "agent";
  label: string;
  detail?: string;
  meta?: string;
  href: string;
};

const ROUTES: Action[] = [
  { id: "loops", group: "navigate", label: "loops", detail: "workspace · all loops", href: "/loops" },
  { id: "new", group: "navigate", label: "new loop", detail: "wizard · register an agent", href: "/loops/new" },
  { id: "runs", group: "navigate", label: "runs", detail: "workspace · history", href: "/runs" },
  { id: "agents", group: "navigate", label: "agents", detail: "reference catalog", href: "/agents" },
  { id: "strategies", group: "navigate", label: "strategies", detail: "library · v0", href: "/strategies" },
  { id: "rubrics", group: "navigate", label: "rubrics", detail: "ada · per-agent criteria", href: "/rubrics" },
  { id: "sim-coder", group: "navigate", label: "run sim · coder", detail: "humaneval · multi-agent", href: "/sim/coder" },
  { id: "sim-humor", group: "navigate", label: "run sim · humor", detail: "newyorker · solo", href: "/sim/humor-captioner" },
  { id: "sim-rag", group: "navigate", label: "run sim · rag", detail: "hotpotqa · tool-heavy", href: "/sim/react-rag-hotpot" },
];

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

export default function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const { data } = useQuery({
    queryKey: ["loops", "palette"],
    queryFn: () => api.listLoops({ limit: 50 }),
    enabled: open,
    staleTime: 30_000,
  });
  const loopActions: Action[] = useMemo(
    () => (data?.loops ?? []).map((l) => ({
      id: `loop-${l.id}`,
      group: "loop",
      label: l.name ?? l.id,
      detail: `${l.agent_archetype} · ${l.status} · iter ${l.iters}`,
      meta: relTimeShort(l.started_at),
      href: `/loops/${l.id}`,
    })),
    [data],
  );

  const all = useMemo(() => [...ROUTES, ...loopActions], [loopActions]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((a) =>
      a.label.toLowerCase().includes(q) ||
      (a.detail ?? "").toLowerCase().includes(q),
    );
  }, [all, query]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setCursor(0);
      // focus on next tick after render
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [open]);

  useEffect(() => { setCursor(0); }, [query]);

  if (!open) return null;

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setCursor((c) => Math.min(c + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setCursor((c) => Math.max(c - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const action = filtered[cursor];
      if (action) {
        navigate(action.href);
        onClose();
      }
    } else if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    }
  };

  return (
    <div className="cmd-overlay" onClick={onClose}>
      <div className="cmd-palette" onClick={(e) => e.stopPropagation()}>
        <div className="cmd-input-row">
          <span className="cmd-prompt">›</span>
          <input
            ref={inputRef}
            className="cmd-input"
            placeholder="jump to route or loop, type to filter"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            spellCheck={false}
            autoComplete="off"
          />
          <span className="cmd-hint">esc</span>
        </div>
        <div className="cmd-list">
          {filtered.length === 0 && (
            <div className="cmd-empty">no matches for "{query}"</div>
          )}
          {filtered.map((a, i) => (
            <button
              key={a.id}
              className={`cmd-item ${i === cursor ? "active" : ""}`}
              onClick={() => { navigate(a.href); onClose(); }}
              onMouseEnter={() => setCursor(i)}
            >
              <span className={`cmd-group cmd-group-${a.group}`}>{a.group === "navigate" ? "go" : a.group}</span>
              <span className="cmd-label">{a.label}</span>
              {a.detail && <span className="cmd-detail">{a.detail}</span>}
              {a.meta && <span className="cmd-meta">{a.meta}</span>}
            </button>
          ))}
        </div>
        <div className="cmd-footer">
          <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
          <span><kbd>↵</kbd> open</span>
          <span><kbd>esc</kbd> close</span>
        </div>
      </div>
    </div>
  );
}
