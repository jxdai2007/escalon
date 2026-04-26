import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  loopId: string;
}

export function ExportPanel({ loopId }: Props) {
  const [mcpJson, setMcpJson] = useState<string | null>(null);
  const [mcpError, setMcpError] = useState<string | null>(null);
  const [mcpLoading, setMcpLoading] = useState(false);

  async function handleShowMcp() {
    setMcpError(null);
    setMcpLoading(true);
    try {
      const config = await api.fetchExportMcpConfig(loopId);
      setMcpJson(JSON.stringify(config, null, 2));
    } catch (e) {
      setMcpError(e instanceof Error ? e.message : "Failed to load MCP config");
    } finally {
      setMcpLoading(false);
    }
  }

  return (
    <div className="export-panel">
      <h3 className="export-panel__title">Export agent</h3>
      <div className="export-panel__buttons">
        <a
          href={api.exportPythonUrl(loopId)}
          download
          className="btn btn--secondary"
        >
          Download .py
        </a>
        <a
          href={api.exportSpecUrl(loopId)}
          download
          className="btn btn--secondary"
        >
          Download spec.json
        </a>
        <button
          className="btn btn--secondary"
          onClick={handleShowMcp}
          disabled={mcpLoading}
        >
          {mcpLoading ? "Loading…" : "MCP config"}
        </button>
      </div>
      {mcpError && <p className="export-panel__error">{mcpError}</p>}
      {mcpJson && (
        <details className="export-panel__mcp" open>
          <summary>claude_desktop_config.json snippet</summary>
          <pre className="export-panel__code">{mcpJson}</pre>
        </details>
      )}
    </div>
  );
}
