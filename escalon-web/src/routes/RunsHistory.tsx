// RunsHistory — terminal/past runs history page.

import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import AppHeader from "@/components/AppHeader";
import { StatusDot } from "@/components/primitives";
import { api } from "@/lib/api";
import type { LoopStatus } from "@/lib/types";

const TERMINAL_STATUSES: LoopStatus[] = ["halted", "error"];

function formatStarted(iso?: string) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(+d)) return iso;
  const now = Date.now();
  const diff = Math.round((now - +d) / 1000);
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  return d.toISOString().slice(0, 10);
}

export default function RunsHistory() {
  const navigate = useNavigate();
  const { data, isLoading } = useQuery({
    queryKey: ["loops"],
    queryFn: () => api.listLoops({ limit: 100 }),
    refetchInterval: 3_000,
  });
  const allLoops = data?.loops ?? [];
  // Client-side filter to terminal statuses
  const loops = allLoops.filter((l) => TERMINAL_STATUSES.includes(l.status as LoopStatus));

  return (
    <main className="main">
      <AppHeader crumbs={["workspace", "runs", "history"]} />
      <div className="real-page">
        <h1>past runs</h1>
        {isLoading && <p className="lede">loading…</p>}
        <table className="table">
          <thead>
            <tr>
              <th style={{ paddingLeft: 0 }}>loop</th>
              <th>status</th>
              <th>iters</th>
              <th>Δ</th>
              <th>started</th>
            </tr>
          </thead>
          <tbody>
            {loops.map((l) => {
              const delta = (l as any).delta ?? 0;
              const iters = (l as any).iters ?? (l as any).iter_count ?? 0;
              const started = (l as any).started_at ?? (l as any).created_at;
              return (
                <tr key={l.id} onClick={() => navigate(`/loops/${l.id}`)} style={{ cursor: "pointer" }}>
                  <td>
                    <span style={{ color: "var(--color-text-primary)" }}>{l.name}</span>
                    <span style={{ color: "var(--color-text-faint)", fontSize: 10, marginLeft: 8 }}>{l.id}</span>
                  </td>
                  <td>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <StatusDot status={l.status} />
                      <span style={{ color: "var(--color-text-secondary)" }}>{l.status}</span>
                    </span>
                  </td>
                  <td style={{ color: "var(--color-text-secondary)" }}>{iters}</td>
                  <td className={delta >= 0 ? "delta-pos" : "delta-neg"}>
                    {delta >= 0 ? "+" : ""}{Number(delta).toFixed(2)}
                  </td>
                  <td style={{ color: "var(--color-text-muted)" }}>{formatStarted(started)}</td>
                </tr>
              );
            })}
            {!isLoading && loops.length === 0 && (
              <tr>
                <td colSpan={5} style={{ color: "var(--color-text-faint)", padding: "16px 0" }}>
                  no history yet — completed and halted runs will appear here.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </main>
  );
}
