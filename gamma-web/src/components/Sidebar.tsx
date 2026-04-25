import { Link, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { LoopListEntry } from "../lib/types";

export function Sidebar() {
  const location = useLocation();
  const { data } = useQuery({
    queryKey: ["loops", "sidebar"],
    queryFn: () => api.listLoops({ limit: 5 }),
    refetchInterval: 5000,
  });
  const recent: LoopListEntry[] = data?.loops ?? [];

  return (
    <nav className="w-[var(--sidebar-w)] h-full flex flex-col border-r border-border bg-bg">
      <div className="px-5 pt-5 pb-6">
        <h2 className="font-mono text-lg font-medium tracking-tight">gamma</h2>
        <p className="text-[11px] uppercase tracking-wider text-text-muted mt-0.5">
          autoresearch for agents
        </p>
      </div>

      <div className="px-4 mb-6">
        <Link
          to="/new"
          className="block text-center py-2 rounded bg-accent text-[color:var(--color-accent-fg)] font-mono text-sm font-medium hover:brightness-110 transition-[filter]"
        >
          + new loop
        </Link>
      </div>

      <div className="px-5">
        <p className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
          recent
        </p>
      </div>

      <ul className="flex-1 overflow-auto px-2 space-y-0.5">
        {recent.length === 0 && (
          <li className="px-3 py-2 text-xs text-text-muted font-mono">
            no loops yet
          </li>
        )}
        {recent.map((l) => {
          const active = location.pathname === `/loops/${l.id}`;
          return (
            <li key={l.id}>
              <Link
                to={`/loops/${l.id}`}
                className={`block px-3 py-1.5 rounded hover:bg-surface-hover text-sm transition-colors ${
                  active ? "bg-surface-hover border-l-2 border-accent" : ""
                }`}
              >
                <div className="flex items-center">
                  <span className={`status-dot ${l.status}`} />
                  <span className="font-mono text-xs truncate">
                    {l.name ?? l.id.slice(0, 12)}
                  </span>
                </div>
                <p className="text-[11px] text-text-muted ml-3.5 mt-0.5 font-mono">
                  iter {l.iters} ·{" "}
                  <span
                    className={
                      l.delta >= 0
                        ? "text-[color:var(--color-status-accepted)]"
                        : "text-[color:var(--color-status-rejected)]"
                    }
                  >
                    {l.delta >= 0 ? "+" : ""}
                    {l.delta.toFixed(2)}
                  </span>
                </p>
              </Link>
            </li>
          );
        })}
      </ul>

      <div className="px-5 py-4 border-t border-border">
        <Link
          to="/"
          className="text-xs text-accent hover:underline font-mono"
        >
          view all →
        </Link>
      </div>
    </nav>
  );
}
