import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Sparkline } from "../components/Sparkline";
import type { LoopListEntry, LoopStatus } from "../lib/types";

const FILTERS: Array<LoopStatus | "all"> = [
  "all",
  "running",
  "plateau",
  "halted",
  "error",
];

export default function LoopList() {
  const [filter, setFilter] = useState<LoopStatus | "all">("all");
  const navigate = useNavigate();

  const { data, isLoading } = useQuery({
    queryKey: ["loops", filter],
    queryFn: () =>
      api.listLoops({
        limit: 50,
        ...(filter !== "all" ? { status: filter } : {}),
      }),
    refetchInterval: 5000,
  });

  const loops: LoopListEntry[] = data?.loops ?? [];

  return (
    <div className="flex-1 overflow-auto">
      <div className="px-6 py-6">
        <div className="flex items-center justify-between mb-5">
          <h1 className="font-mono text-2xl">loops</h1>
          <div className="flex gap-1">
            {FILTERS.map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className={`text-xs px-2.5 py-1 rounded border font-mono transition-colors ${
                  filter === f
                    ? "border-accent text-accent"
                    : "border-border text-text-secondary hover:bg-surface-hover"
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        </div>

        {isLoading ? (
          <p className="text-text-muted text-xs font-mono">loading…</p>
        ) : loops.length === 0 ? (
          <div className="py-24 text-center">
            <p className="text-text-secondary">no loops yet.</p>
            <Link
              to="/new"
              className="text-accent hover:underline mt-2 inline-block font-mono text-sm"
            >
              start your first →
            </Link>
          </div>
        ) : (
          <div className="border border-border rounded overflow-hidden">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-[11px] uppercase tracking-wider text-text-muted bg-surface border-b border-border">
                  <th className="py-2.5 px-4">name</th>
                  <th className="py-2.5 px-2">agent</th>
                  <th className="py-2.5 px-2">status</th>
                  <th className="py-2.5 px-2">baseline → best</th>
                  <th className="py-2.5 px-2">Δ</th>
                  <th className="py-2.5 px-2">layer</th>
                  <th className="py-2.5 px-2">iter</th>
                  <th className="py-2.5 px-2">started</th>
                  <th className="py-2.5 px-2">trend</th>
                </tr>
              </thead>
              <tbody>
                {loops.map((l) => (
                  <tr
                    key={l.id}
                    onClick={() => navigate(`/loops/${l.id}`)}
                    className="border-b border-border last:border-0 hover:bg-surface-hover cursor-pointer transition-colors"
                  >
                    <td className="py-2.5 px-4 truncate max-w-[200px]">
                      {l.name ?? l.id.slice(0, 12)}
                    </td>
                    <td className="px-2 text-text-secondary">
                      {l.agent_archetype}
                    </td>
                    <td className="px-2">
                      <span className={`status-dot ${l.status}`} />
                      <span className="text-text-secondary">{l.status}</span>
                    </td>
                    <td className="px-2">
                      {l.baseline_score.toFixed(2)} →{" "}
                      <span className="text-text-primary">
                        {l.best_score.toFixed(2)}
                      </span>
                    </td>
                    <td
                      className={`px-2 ${
                        l.delta >= 0
                          ? "text-[color:var(--color-status-accepted)]"
                          : "text-[color:var(--color-status-rejected)]"
                      }`}
                    >
                      {l.delta >= 0 ? "+" : ""}
                      {l.delta.toFixed(2)}
                    </td>
                    <td className="px-2 text-text-secondary">{l.layers}</td>
                    <td className="px-2 text-text-secondary">{l.iters}</td>
                    <td className="px-2 text-text-muted">
                      {relTime(l.started_at)}
                    </td>
                    <td className="px-2">
                      <Sparkline values={l.score_by_layer} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function relTime(iso: string): string {
  const d = new Date(iso);
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return `${Math.floor(diff)}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}
