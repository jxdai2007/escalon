import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import type { BakeoffSource } from "../../lib/types";
import { parseTaskBlob } from "./TaskListInput.parser";
import {
  type UnifiedAction,
  type UnifiedWizardState,
} from "./wizard-state";

interface Props {
  state: UnifiedWizardState;
  dispatch: (a: UnifiedAction) => void;
}

const TABS: { source: BakeoffSource; label: string; sub: string }[] = [
  { source: "codebase",  label: "upload agent",      sub: "GitHub repo or local path" },
  { source: "task_list", label: "paste tasks",       sub: "one task per line, JSON ok" },
  { source: "intent",    label: "describe in words", sub: "we expand to tasks via LLM" },
];

export function StepInput({ state, dispatch }: Props) {
  const [params] = useSearchParams();
  useEffect(() => {
    const q = params.get("source");
    if (q && (q === "codebase" || q === "task_list" || q === "intent") && q !== state.source) {
      dispatch({ type: "SET_SOURCE", source: q });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="wizard-card">
      <div className="wizard-card-head">
        <h2>provide your input</h2>
        <p>pick a source. you can mix-and-match later.</p>
      </div>

      <div role="tablist" className="wizard-tabs" style={{ display: "flex", gap: 6, borderBottom: "1px solid var(--color-border)", marginBottom: 16 }}>
        {TABS.map((t) => (
          <button
            key={t.source}
            role="tab"
            aria-selected={state.source === t.source}
            onClick={() => dispatch({ type: "SET_SOURCE", source: t.source })}
            className={`wizard-tab ${state.source === t.source ? "active" : ""}`}
            style={{
              padding: "8px 14px",
              border: "none",
              borderBottom: `2px solid ${state.source === t.source ? "var(--color-mint)" : "transparent"}`,
              background: "transparent",
              color: state.source === t.source ? "var(--color-text-primary)" : "var(--color-text-muted)",
              cursor: "pointer",
              fontFamily: "var(--font-mono)",
              fontSize: 11,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
            }}
            title={t.sub}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="wizard-card-body">
        {state.source === "codebase" && <CodebasePanel state={state} dispatch={dispatch} />}
        {state.source === "task_list" && <TaskListPanel state={state} dispatch={dispatch} />}
        {state.source === "intent" && <IntentPanel state={state} dispatch={dispatch} />}
      </div>
    </div>
  );
}

function CodebasePanel({ state, dispatch }: Props) {
  const refs = useQuery({
    queryKey: ["reference-agents"],
    queryFn: () => api.listReferenceAgents(),
  });
  return (
    <div>
      <div className="field">
        <label className="field-label">repo url</label>
        <input
          type="url"
          className="input"
          value={state.repo_url}
          onChange={(e) => dispatch({ type: "SET_REPO", repo_url: e.target.value })}
          placeholder="https://github.com/owner/repo"
        />
      </div>
      <div className="field">
        <label className="field-label">or local path</label>
        <input
          type="text"
          className="input"
          value={state.repo_path}
          onChange={(e) => dispatch({ type: "SET_REPO", repo_path: e.target.value })}
          placeholder="/Users/.../my-agent"
        />
      </div>
      <div className="field">
        <span className="field-label">or pick a reference agent</span>
        {refs.isLoading && <p className="muted">loading library…</p>}
        {refs.error && <p className="error">library unavailable, paste agent code instead</p>}
        {refs.data && (
          <div className="radio-grid">
            {refs.data.agents.map((a) => (
              <button
                key={a.id}
                type="button"
                className="radio-card"
                onClick={() => dispatch({ type: "SET_REPO", repo_path: `reference:${a.id}` })}
              >
                <div className="name">{a.name}</div>
                <div className="desc">{a.archetype}</div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function TaskListPanel({ state, dispatch }: Props) {
  return (
    <div>
      <div className="field">
        <label className="field-label">paste tasks (one per line; or JSON array)</label>
        <textarea
          className="textarea"
          rows={10}
          defaultValue={state.tasks.map((t) => t.input).join("\n")}
          onBlur={(e) => {
            const parsed = parseTaskBlob(e.target.value);
            dispatch({ type: "SET_TASKS", tasks: parsed });
          }}
          placeholder={"summarize the email below…\nwrite a haiku about Tuesday\n…"}
        />
      </div>
      <div className="muted">
        {state.tasks.length} tasks · {state.tasks.filter((t) => t.accepted).length} accepted
      </div>
    </div>
  );
}

function IntentPanel({ state, dispatch }: Props) {
  const expand = useMutation({
    mutationFn: () =>
      api.expandTasks({
        description: state.description,
        values_text: state.values_text || undefined,
        n: undefined,
      }),
    onSuccess: (res) => dispatch({ type: "SET_TASKS", tasks: res.tasks }),
  });
  return (
    <div>
      <div className="field">
        <label className="field-label">description</label>
        <textarea
          className="textarea"
          rows={5}
          value={state.description}
          onChange={(e) => dispatch({ type: "SET_DESCRIPTION", description: e.target.value })}
          placeholder="describe what your agent should do…"
        />
      </div>
      <div className="field">
        <label className="field-label">values (optional)</label>
        <textarea
          className="textarea"
          rows={3}
          value={state.values_text}
          onChange={(e) => dispatch({ type: "SET_VALUES_TEXT", values_text: e.target.value })}
          placeholder="constraints / style / things to avoid"
        />
      </div>
      <div className="field">
        <button type="button" className="btn-primary" onClick={() => expand.mutate()} disabled={!state.description.trim() || expand.isPending}>
          {expand.isPending ? "expanding…" : "expand to tasks"}
        </button>
        {expand.error && <p className="error">expansion failed: {String(expand.error)} · retry</p>}
      </div>
      {state.tasks.length > 0 && (
        <div className="field">
          <span className="field-label">{state.tasks.length} preview tasks</span>
          <ul className="task-list">
            {state.tasks.slice(0, 5).map((t) => (
              <li key={t.id}>{t.input.slice(0, 120)}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
