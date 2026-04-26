import { Kbd } from "./primitives";

interface AppHeaderProps {
  crumbs?: string[];
  right?: React.ReactNode;
}
export default function AppHeader({ crumbs = [], right = null }: AppHeaderProps) {
  return (
    <header className="app-header" aria-label="page header">
      <nav className="crumbs" aria-label="breadcrumb">
        {crumbs.map((c, i) => (
          <span key={i} className="crumb-frag">
            {i > 0 && <span className="sep" aria-hidden="true">/</span>}
            <span
              className={i === crumbs.length - 1 ? "current" : ""}
              aria-current={i === crumbs.length - 1 ? "page" : undefined}
            >{c}</span>
          </span>
        ))}
      </nav>
      <div className="right">
        {right}
        <Kbd title="open command palette · jump to any loop, agent, or page">⌘K</Kbd>
      </div>
    </header>
  );
}
