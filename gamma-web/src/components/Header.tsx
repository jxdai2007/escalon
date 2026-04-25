import { useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";

export function Header() {
  const { pathname } = useLocation();
  const loopMatch = pathname.match(/^\/loops\/([^/]+)/);
  const loopId = loopMatch?.[1];

  if (loopId) return <LoopHeader loopId={loopId} />;
  if (pathname === "/new") return <SimpleHeader title="new loop" />;
  return <SimpleHeader title="loops" />;
}

function SimpleHeader({ title }: { title: string }) {
  return (
    <header className="h-[var(--header-h)] border-b border-border px-6 flex items-center">
      <h2 className="font-mono text-sm text-text-secondary">{title}</h2>
    </header>
  );
}

function LoopHeader({ loopId }: { loopId: string }) {
  const qc = useQueryClient();
  const handleHalt = async () => {
    if (!confirm("halt this loop?")) return;
    try {
      await api.halt(loopId);
      qc.invalidateQueries({ queryKey: ["loops"] });
    } catch (e) {
      console.warn("halt failed", e);
    }
  };
  return (
    <header className="h-[var(--header-h)] border-b border-border px-6 flex items-center justify-between">
      <div className="flex items-center gap-3 font-mono text-sm">
        <span className="text-text-muted">loop</span>
        <span>{loopId}</span>
      </div>
      <div className="flex gap-2">
        <button
          disabled
          className="text-xs px-3 py-1 border border-border rounded text-text-muted disabled:cursor-not-allowed"
          title="v0: pause not wired"
        >
          pause
        </button>
        <button
          onClick={handleHalt}
          className="text-xs px-3 py-1 border border-border rounded hover:bg-surface-hover text-text-secondary"
        >
          halt
        </button>
      </div>
    </header>
  );
}
