import { useState } from "react";
import type { UserDirective } from "../lib/types";

interface DirectiveFormProps {
  loopId: string;
  strategies: string[];
  targets: string[];
  onSubmit: (directive: UserDirective) => Promise<void>;
}

export function DirectiveForm({
  strategies,
  targets,
  onSubmit,
}: DirectiveFormProps) {
  const [strategy, setStrategy] = useState("");
  const [target, setTarget] = useState("");
  const [instruction, setInstruction] = useState("");
  const [status, setStatus] = useState<"idle" | "submitting" | "queued" | "error">(
    "idle",
  );
  const [err, setErr] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!strategy || !target) return;
    setStatus("submitting");
    setErr(null);
    try {
      await onSubmit({
        kind: "try_strategy",
        strategy,
        target,
        nl_instruction: instruction || null,
      });
      setStatus("queued");
      setStrategy("");
      setTarget("");
      setInstruction("");
      setTimeout(() => setStatus("idle"), 2000);
    } catch (e2) {
      setStatus("error");
      setErr(e2 instanceof Error ? e2.message : String(e2));
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-2 text-xs">
      <select
        value={strategy}
        onChange={(e) => setStrategy(e.target.value)}
        className="w-full bg-bg border border-border rounded px-2 py-1.5 font-mono text-xs focus:outline-none focus:border-accent"
      >
        <option value="">strategy…</option>
        {strategies.map((s) => (
          <option key={s} value={s}>
            {s}
          </option>
        ))}
      </select>
      <select
        value={target}
        onChange={(e) => setTarget(e.target.value)}
        className="w-full bg-bg border border-border rounded px-2 py-1.5 font-mono text-xs focus:outline-none focus:border-accent"
        disabled={targets.length === 0}
      >
        <option value="">target block…</option>
        {targets.map((t) => (
          <option key={t} value={t}>
            {t}
          </option>
        ))}
      </select>
      <textarea
        value={instruction}
        onChange={(e) => setInstruction(e.target.value)}
        placeholder="rationale (optional)…"
        rows={2}
        className="w-full bg-bg border border-border rounded px-2 py-1.5 text-xs font-sans resize-none focus:outline-none focus:border-accent"
      />
      <button
        type="submit"
        disabled={!strategy || !target || status === "submitting"}
        className="w-full py-1.5 bg-accent text-[color:var(--color-accent-fg)] rounded font-medium disabled:opacity-40 disabled:cursor-not-allowed"
      >
        {status === "submitting" ? "submitting…" : "submit directive"}
      </button>
      {status === "queued" && (
        <p className="text-[color:var(--color-status-accepted)] text-[11px]">
          queued
        </p>
      )}
      {status === "error" && (
        <p className="text-[color:var(--color-status-rejected)] text-[11px]">
          {err?.includes("501") ? "directives not wired in v0" : (err ?? "error")}
        </p>
      )}
    </form>
  );
}
