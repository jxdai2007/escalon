import type { DiscoveryFindingPayload } from "@/lib/types";

interface Props {
  finding: DiscoveryFindingPayload;
}

function shortVenue(components: DiscoveryFindingPayload["authority_components"]): string | null {
  if (!components?.venue_tier) return null;
  return components.venue_tier;
}

export function PaperCard({ finding }: Props) {
  const arxivId = finding.source_url.match(/arxiv\.org\/abs\/([\d.]+)/)?.[1] ?? null;
  const venue = shortVenue(finding.authority_components);
  const cites = finding.authority_components?.citations;
  const recencyYrs = finding.authority_components?.recency_years;
  const hasCode = finding.authority_components?.has_code;

  return (
    <a
      href={finding.source_url}
      target="_blank"
      rel="noreferrer noopener"
      className="lvr-paper-card"
    >
      <div className="lvr-paper-tags">
        {arxivId && <span className="lvr-tag arxiv">{arxivId}</span>}
        {venue && <span className="lvr-tag venue">{venue}</span>}
        {hasCode && <span className="lvr-tag">code↗</span>}
      </div>
      <div className="lvr-paper-title">{finding.title}</div>
      <div className="lvr-paper-authority">
        <span className="lab">authority</span>
        <div className="bar"><div style={{ width: `${Math.round(finding.authority_score * 100)}%` }} /></div>
        <span className="num">{finding.authority_score.toFixed(2)}</span>
      </div>
      {finding.excerpt && (
        <div className="lvr-paper-excerpt">{finding.excerpt}</div>
      )}
      <div className="lvr-paper-cite">
        {cites != null && <span><strong>{cites.toLocaleString()}</strong> cites</span>}
        {recencyYrs != null && <span><strong>{recencyYrs} yrs</strong> recent</span>}
        <span style={{ marginLeft: "auto", color: "var(--color-accent)" }}>open ↗</span>
      </div>
    </a>
  );
}
