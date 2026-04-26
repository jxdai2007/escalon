import { useEffect, useMemo } from "react";
import { useOpenRouterModels } from "../../lib/openrouter";

interface Props {
  selected: string[];
  onChange: (models: string[]) => void;
  curated?: string[];
}

const DEFAULT_CURATED = [
  "openai/gpt-4o-mini",
  "anthropic/claude-haiku-4.5",
  "anthropic/claude-sonnet-4-5",
  "meta-llama/llama-3.3-70b-instruct",
  "google/gemini-2.5-flash",
];

function tierFor(modelId: string): "cheap" | "mid" | "pricey" {
  if (modelId.includes("haiku") || modelId.includes("mini") || modelId.includes("flash")) return "cheap";
  if (modelId.includes("sonnet") || modelId.includes("70b")) return "mid";
  return "pricey";
}

export default function ModelPicker({ selected, onChange, curated }: Props) {
  const { data: catalog, isLoading } = useOpenRouterModels();

  const list = useMemo(() => {
    const ids = curated ?? DEFAULT_CURATED;
    if (!catalog) return ids.map((id) => ({ id }));
    const set = new Set(ids);
    return catalog.filter((m) => set.has(m.id));
  }, [catalog, curated]);

  // Auto-select the first 2 models on first render if nothing is selected.
  useEffect(() => {
    if (selected.length === 0 && list.length >= 2) {
      onChange(list.slice(0, 2).map((m) => m.id));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list]);

  function toggle(id: string) {
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  }

  return (
    <div className="model-picker">
      {isLoading && <div className="wizard-helper">loading model catalog…</div>}
      <div className="model-picker-grid">
        {list.map((m) => {
          const tier = tierFor(m.id);
          const checked = selected.includes(m.id);
          return (
            <label
              key={m.id}
              className={`model-picker-row ${checked ? "selected" : ""}`}
            >
              <input
                type="checkbox"
                checked={checked}
                onChange={() => toggle(m.id)}
              />
              <span className="model-picker-id">{m.id}</span>
              <span className={`model-picker-tier model-picker-tier-${tier}`}>{tier}</span>
            </label>
          );
        })}
      </div>
      <p className="wizard-helper">
        {selected.length} model{selected.length === 1 ? "" : "s"} selected.
        {selected.length < 2 && " pick at least 2 to make the matrix interesting."}
      </p>
    </div>
  );
}
