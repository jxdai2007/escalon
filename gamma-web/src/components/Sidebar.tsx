import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useUIStore } from "@/store/useUIStore";
import { CubeC, StatusDot } from "./primitives";

interface NavItemProps {
  to: string;
  label: string;
  icon: React.ReactNode;
  end?: boolean;
  badge?: string;
  title?: string;
}
function NavItem({ to, label, icon, end, badge, title }: NavItemProps) {
  return (
    <li>
      <NavLink
        to={to}
        end={end}
        className={({ isActive }) => `sidebar-item ${isActive ? "active" : ""}`}
        title={title}
      >
        {icon}
        <span className="name">{label}</span>
        {badge && (
          <span style={{
            marginLeft: "auto",
            fontFamily: "var(--font-mono)",
            fontSize: 9,
            color: "var(--color-mint)",
            padding: "1px 6px",
            border: "1px solid var(--color-mint)",
            borderRadius: 2,
            opacity: 0.8,
          }}>{badge}</span>
        )}
      </NavLink>
    </li>
  );
}

export default function Sidebar() {
  const location = useLocation();
  const recentIds = useUIStore((s) => s.recentLoopIds);
  const { data } = useQuery({
    queryKey: ["loops", "sidebar"],
    queryFn: () => api.listLoops({ limit: 20 }),
    refetchInterval: 5_000,
  });

  const all = data?.loops ?? [];
  // Sidebar: prefer recently-visited loops; else first 5 from server.
  const recent = (() => {
    if (recentIds.length > 0) {
      const map = new Map(all.map((l) => [l.id, l]));
      return recentIds.map((id) => map.get(id)).filter(Boolean) as typeof all;
    }
    return all.slice(0, 5);
  })();

  // Flash a recent-loop row when its delta improves (live signal for triage)
  const [flashIds, setFlashIds] = useState<Set<string>>(new Set());
  const prevDeltas = useRef<Map<string, number>>(new Map());
  useEffect(() => {
    const next = new Set<string>();
    recent.forEach((l) => {
      const prev = prevDeltas.current.get(l.id);
      if (prev != null && l.delta > prev + 0.001) next.add(l.id);
      prevDeltas.current.set(l.id, l.delta);
    });
    if (next.size === 0) return;
    setFlashIds(next);
    const t = setTimeout(() => setFlashIds(new Set()), 1100);
    return () => clearTimeout(t);
  }, [recent]);

  // Live clock in footer — updated every 30s. session signal, not vanity.
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(id);
  }, []);
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");

  return (
    <nav className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-mark"><CubeC size={28}/></div>
        <div className="brand-text">
          <div className="name">[ Escalon ]</div>
          <div className="ver">v0.3 · agent lab</div>
        </div>
      </div>
      <div className="sidebar-cta">
        <Link className="btn-primary" to="/sim/coder">
          <svg width="10" height="10" viewBox="0 0 12 12" fill="none"><path d="M3 2v8l7-4z" fill="#0a1530"/></svg>
          run sim
        </Link>
        <Link
          className="btn-ghost"
          to="/loops/new"
          style={{
            marginTop: 6, padding: "6px 10px", width: "100%",
            justifyContent: "center", display: "flex", gap: 6, alignItems: "center",
          }}
        >+ new loop</Link>
      </div>
      <div className="sidebar-section">
        <div className="label">workspace</div>
        <ul className="sidebar-list">
          <NavItem to="/start" end label="new loop" title="wizard to create a new optimization loop" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M6 1v10M1 6h10" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
          <NavItem to="/loops" end label="loops" title="optimization loops · live runs and lineage trees" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><rect x="1.5" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="1.5" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/sim/coder" label="run sim" badge="NEW" title="end-to-end pipeline simulation · introspect, diagnose, select, execute, compare" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M3 2v8l7-4z" stroke="currentColor" strokeLinejoin="round"/></svg>
          }/>
          <NavItem to="/agents" label="agents" title="reference agent catalog · the demo agents you can drop in" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="6" cy="3" r="1.5" stroke="currentColor"/><circle cx="3" cy="9" r="1.5" stroke="currentColor"/><circle cx="9" cy="9" r="1.5" stroke="currentColor"/><path d="M5 4.5L4 7.5M7 4.5L8 7.5" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/strategies" label="strategies" title="strategy catalog · prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress · with paper citations and veto rules" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 9V3M5 9V5M8 9V7M2 9h8" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
          <NavItem to="/rubrics" label="rubrics" title="task-specific scoring criteria · what the judge panel scores against" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2h8v8H2zM2 5h8M5 2v8" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/runs" label="runs" title="recent variant runs across all loops" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 6h8M2 3h8M2 9h8" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
          <NavItem to="/about" label="about" title="project description, paper references, terms" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="6" cy="6" r="4.5" stroke="currentColor"/><path d="M6 4v0M6 5.5v3" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
        </ul>
        <div className="label">recent loops</div>
        <ul className="sidebar-list">
          {recent.length === 0 && (
            <li style={{ padding: "6px 10px", color: "var(--color-text-faint)", fontSize: 11 }}>
              no loops yet
            </li>
          )}
          {recent.map((l) => {
            const active = location.pathname === `/loops/${l.id}`;
            const flash = flashIds.has(l.id);
            return (
              <li key={l.id}>
                <Link
                  to={`/loops/${l.id}`}
                  className={`sidebar-item ${active ? "active" : ""}${flash ? " flash-up" : ""}`}
                >
                  <StatusDot status={l.status}/>
                  <span className="name">{l.name ?? l.id}</span>
                  <span
                    className={l.delta >= 0 ? "delta-pos" : "delta-neg"}
                    style={{ fontSize: 10 }}
                  >
                    {l.delta >= 0 ? "+" : ""}{l.delta.toFixed(2)}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
      <div className="sidebar-footer">
        <div className="row">
          <div className="avatar" aria-hidden="true">γ</div>
          <div style={{flex: 1}}>session · local · {hh}:{mm}</div>
          <span style={{color: "var(--color-status-accepted)"}} aria-hidden="true">●</span>
        </div>
      </div>
    </nav>
  );
}
