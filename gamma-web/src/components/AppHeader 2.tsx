import { Kbd } from "./primitives";

interface AppHeaderProps {
  crumbs?: string[];
  right?: React.ReactNode;
}
export default function AppHeader({ crumbs = [], right = null }: AppHeaderProps) {
  return (
    <header className="app-header">
      <div className="crumbs">
        {crumbs.map((c, i) => (
          <span key={i} className="crumb-frag">
            {i > 0 && <span className="sep">/</span>}
            <span className={i === crumbs.length - 1 ? "current" : ""}>{c}</span>
          </span>
        ))}
      </div>
      <div className="right">
        {right}
        <Kbd>⌘K</Kbd>
      </div>
    </header>
  );
}
