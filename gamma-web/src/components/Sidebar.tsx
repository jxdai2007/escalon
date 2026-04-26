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
        <Link
          className="btn-primary"
          to="/runs/new"
          style={{
            padding: "6px 10px", width: "100%",
            justifyContent: "center", display: "flex", gap: 6, alignItems: "center",
          }}
        >+ new run</Link>
      </div>
      <div className="sidebar-section">
        <div className="label">workspace</div>
        <ul className="sidebar-list">
          <NavItem to="/" end label="home" title="project overview, papers, how it works" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 6L6 2L10 6V10H2V6Z" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/runs" end label="runs" title="live optimization runs" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><rect x="1.5" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="1.5" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="1.5" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/><rect x="7" y="7" width="3.5" height="3.5" rx="0.5" stroke="currentColor"/></svg>
          }/>
          <NavItem to="/runs/past" label="history" title="past runs · finished, halted, errored" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 3h8M2 6h8M2 9h6" stroke="currentColor" strokeLinecap="round"/></svg>
          }/>
          <NavItem to="/agents" label="agents" title="reference agent catalog" icon={
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="6" cy="3" r="1.5" stroke="currentColor"/><circle cx="3" cy="9" r="1.5" stroke="currentColor"/><circle cx="9" cy="9" r="1.5" stroke="currentColor"/><path d="M5 4.5L4 7.5M7 4.5L8 7.5" stroke="currentColor"/></svg>
          }/>
        </ul>
        <div className="label">recent runs</div>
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
