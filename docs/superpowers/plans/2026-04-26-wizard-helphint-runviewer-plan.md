# Wizard polish + HelpHint popover + RunViewer gate fix — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace native `title=` HelpHint with a styled portal popover, relax RunViewer's "run not found" gate so loop-only past runs render the frozen view, and polish the wizard StepInput screen (goal cards, tabs, labels, spacing, reference cards, next button, helper text).

**Architecture:** Pure frontend changes in `escalon-web`. Three concerns split across four parallel agents to avoid file conflicts: (A) HelpHint TSX, (B) RunViewer TSX, (C) Wizard TSX, (D) all `cognition.css` edits owned by a single agent.

**Tech Stack:** React 18, TypeScript, React Router, React Query, plain CSS with design tokens, Vitest (`*.spec.ts(x)`), Node test runner pattern (existing tests use `node:test` style).

**Spec:** `docs/superpowers/specs/2026-04-26-wizard-helphint-runviewer-design.md`

---

## File map

| File | Owner agent | What changes |
|------|-------------|--------------|
| `escalon-web/src/components/primitives.tsx` | A | Replace `HelpHint` with portal popover |
| `escalon-web/src/components/primitives.spec.tsx` (new) | A | HelpHint behavior tests |
| `escalon-web/src/routes/RunViewer.tsx` | B | Relax gate; guard sub-views for null bakeoff |
| `escalon-web/src/routes/RunViewer.spec.tsx` (new) | B | Loop-only render test |
| `escalon-web/src/components/wizard/StepInput.tsx` | C | Goal/tab/label/reference card markup tweaks; archetype glyphs; helper text move; footer split |
| `escalon-web/src/design-system/cognition.css` | D | `.help-pop`, `.help-hint` centering, `.wizard-tab`, `.radio-card.active`, `.rule-faint`, `.btn-primary:disabled`, `.wizard-card-foot` flex, label text-transform |

D edits a single file in 6 distinct line regions; A/B/C own their TSX exclusively. No two agents write to the same file.

---

## Pre-flight (single agent, sequential)

### Task 0: Baseline + branch

- [ ] **Step 0.1: Verify clean state**

```bash
cd /Users/jollenshoulddai/Desktop/gamma
git status
```

Expected: working tree clean OR only the pre-existing modified files listed in initial git status. Do NOT touch those files.

- [ ] **Step 0.2: Verify build + tests baseline**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm test
```

Expected: build succeeds, tests pass (record any pre-existing failures so they aren't blamed on this work).

---

## Agent A — HelpHint popover (TSX + tests)

### Task A1: Failing popover behavior test

- [ ] **Step A1.1: Create test file**

File: `escalon-web/src/components/primitives.spec.tsx`

```tsx
import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup, waitFor } from "@testing-library/react";
import { HelpHint } from "./primitives";

describe("HelpHint", () => {
  afterEach(() => cleanup());

  it("renders the ? glyph", () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    expect(screen.getByRole("button", { name: /archetype/i })).toBeInTheDocument();
  });

  it("opens popover on hover", async () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    const trigger = screen.getByRole("button", { name: /archetype/i });
    fireEvent.mouseEnter(trigger);
    await waitFor(() => {
      expect(screen.getByRole("tooltip")).toBeInTheDocument();
      expect(screen.getByRole("tooltip")).toHaveTextContent("agent shape");
    });
  });

  it("closes popover on mouseleave after grace", async () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    const trigger = screen.getByRole("button", { name: /archetype/i });
    fireEvent.mouseEnter(trigger);
    await waitFor(() => screen.getByRole("tooltip"));
    fireEvent.mouseLeave(trigger);
    await waitFor(
      () => expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
      { timeout: 300 },
    );
  });

  it("opens on focus and closes on blur", async () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    const trigger = screen.getByRole("button", { name: /archetype/i });
    fireEvent.focus(trigger);
    await waitFor(() => screen.getByRole("tooltip"));
    fireEvent.blur(trigger);
    await waitFor(() => expect(screen.queryByRole("tooltip")).not.toBeInTheDocument());
  });

  it("closes on Escape", async () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    const trigger = screen.getByRole("button", { name: /archetype/i });
    fireEvent.focus(trigger);
    await waitFor(() => screen.getByRole("tooltip"));
    fireEvent.keyDown(trigger, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("tooltip")).not.toBeInTheDocument());
  });

  it("does not set native title attribute", () => {
    render(<HelpHint term="archetype" def="agent shape" />);
    const trigger = screen.getByRole("button", { name: /archetype/i });
    expect(trigger).not.toHaveAttribute("title");
  });
});
```

- [ ] **Step A1.2: Run test, expect fail**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx vitest run src/components/primitives.spec.tsx
```

Expected: FAIL — current `HelpHint` uses `title=` attribute and renders a `<span>` not a `<button>`, no portal popover.

- [ ] **Step A1.3: Verify testing-library available**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && grep -E "@testing-library/react|vitest" package.json
```

If `@testing-library/react` is missing, add it: `npm install --save-dev @testing-library/react @testing-library/jest-dom`. If only `node:test` is used in repo, REWRITE the test in the existing pattern instead — match an existing `*.spec.ts(x)` file's style.

### Task A2: Implement HelpHint popover

- [ ] **Step A2.1: Replace HelpHint in primitives.tsx**

File: `escalon-web/src/components/primitives.tsx` — replace lines 93-104 (the existing `HelpHint` interface + component).

```tsx
interface HelpHintProps { term: string; def: string }

export function HelpHint({ term, def }: HelpHintProps) {
  const [open, setOpen] = React.useState(false);
  const [coords, setCoords] = React.useState<{ top: number; left: number; placement: "top" | "bottom" } | null>(null);
  const anchorRef = React.useRef<HTMLButtonElement | null>(null);
  const popoverIdRef = React.useRef(`hh-${Math.random().toString(36).slice(2, 8)}`);
  const closeTimer = React.useRef<number | null>(null);

  const computePosition = React.useCallback(() => {
    const el = anchorRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const popH = 80; // approximate; clamp on render
    const popW = 280;
    const margin = 8;
    let placement: "top" | "bottom" = "top";
    let top = r.top - popH - margin;
    if (top < margin) {
      placement = "bottom";
      top = r.bottom + margin;
    }
    let left = r.left + r.width / 2 - popW / 2;
    left = Math.max(margin, Math.min(window.innerWidth - popW - margin, left));
    setCoords({ top, left, placement });
  }, []);

  const doOpen = React.useCallback(() => {
    if (closeTimer.current) { window.clearTimeout(closeTimer.current); closeTimer.current = null; }
    computePosition();
    setOpen(true);
  }, [computePosition]);

  const doCloseDeferred = React.useCallback(() => {
    if (closeTimer.current) window.clearTimeout(closeTimer.current);
    closeTimer.current = window.setTimeout(() => setOpen(false), 80);
  }, []);

  const doCloseImmediate = React.useCallback(() => {
    if (closeTimer.current) { window.clearTimeout(closeTimer.current); closeTimer.current = null; }
    setOpen(false);
  }, []);

  React.useEffect(() => {
    if (!open) return;
    const onScroll = () => doCloseImmediate();
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", doCloseImmediate);
    return () => {
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", doCloseImmediate);
    };
  }, [open, doCloseImmediate]);

  return (
    <>
      <button
        ref={anchorRef}
        type="button"
        className="help-hint"
        aria-label={`${term}: ${def}`}
        aria-describedby={open ? popoverIdRef.current : undefined}
        onMouseEnter={doOpen}
        onMouseLeave={doCloseDeferred}
        onFocus={doOpen}
        onBlur={doCloseImmediate}
        onKeyDown={(e) => { if (e.key === "Escape") doCloseImmediate(); }}
      >
        ?
      </button>
      {open && coords && ReactDOM.createPortal(
        <div
          id={popoverIdRef.current}
          role="tooltip"
          className={`help-pop open help-pop--${coords.placement}`}
          style={{ top: coords.top, left: coords.left }}
          onMouseEnter={doOpen}
          onMouseLeave={doCloseDeferred}
        >
          <span className="term">{term}</span>
          <span className="def">{def}</span>
        </div>,
        document.body,
      )}
    </>
  );
}
```

- [ ] **Step A2.2: Add React + ReactDOM imports**

At the top of `primitives.tsx`, ensure:

```tsx
import * as React from "react";
import * as ReactDOM from "react-dom";
```

If `React` is already imported as default, change usages to `useState`/`useRef`/`useEffect`/`useCallback` directly to match existing style. Match what other files in this repo do — check `src/routes/RunViewer.tsx` for the import convention.

- [ ] **Step A2.3: Run tests**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx vitest run src/components/primitives.spec.tsx
```

Expected: PASS all 6 tests.

- [ ] **Step A2.4: Run full test suite**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm test
```

Expected: PASS (no regressions).

- [ ] **Step A2.5: Build**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```

Expected: success.

- [ ] **Step A2.6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma && git add escalon-web/src/components/primitives.tsx escalon-web/src/components/primitives.spec.tsx && git commit -m "feat(helphint): portal popover with hover/focus/escape, no native title"
```

---

## Agent B — RunViewer gate fix (TSX + tests)

### Task B1: Failing test for loop-only render

- [ ] **Step B1.1: Inspect RunViewer to understand current sub-views**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && sed -n '90,260p' src/routes/RunViewer.tsx
```

Identify which sub-components dereference `run.bakeoff` and need null guards. Likely candidates: `RunMain`, `BakeoffDoneCanvas`, header crumbs.

- [ ] **Step B1.2: Create test file**

File: `escalon-web/src/routes/RunViewer.spec.tsx`

```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import RunViewer from "./RunViewer";

vi.mock("@/lib/run-entity", () => ({
  useRun: vi.fn(),
}));

import { useRun } from "@/lib/run-entity";

function renderAt(urlId: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/runs/${urlId}`]}>
        <Routes>
          <Route path="/runs/:id" element={<RunViewer />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("RunViewer gate", () => {
  it("renders loop_done view when only loop is set (no bakeoff)", () => {
    (useRun as unknown as ReturnType<typeof vi.fn>).mockReturnValue({
      bakeoff_id: "loop-1",
      loop_id: "loop-1",
      phase: "loop_done",
      bakeoff: null,
      loop: { id: "loop-1", status: "complete", bakeoff_id: null, agent_archetype: "solo", iters: 5 } as any,
      isLoading: false,
      error: null,
    });
    renderAt("loop-1");
    expect(screen.queryByText(/run not found/i)).not.toBeInTheDocument();
  });

  it("still shows run not found when both bakeoff and loop are null", () => {
    (useRun as unknown as ReturnType<typeof vi.fn>).mockReturnValue({
      bakeoff_id: "x",
      loop_id: null,
      phase: "loop_done",
      bakeoff: null,
      loop: null,
      isLoading: false,
      error: new Error("run not found"),
    });
    renderAt("x");
    expect(screen.getByText(/run not found/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step B1.3: Run test, expect fail**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx vitest run src/routes/RunViewer.spec.tsx
```

Expected: FAIL on the first test — current gate `if (run.error || !run.bakeoff)` triggers "run not found" branch.

### Task B2: Relax gate

- [ ] **Step B2.1: Edit gate in RunViewer.tsx**

File: `escalon-web/src/routes/RunViewer.tsx` — line 97.

Change:
```tsx
if (run.error || !run.bakeoff) {
```
to:
```tsx
if (run.error || (!run.bakeoff && !run.loop)) {
```

- [ ] **Step B2.2: Audit + guard sub-views for null bakeoff**

Read `RunViewer.tsx` lines 100-300. For every reference to `run.bakeoff.X`:
- If the section is bakeoff-specific (e.g., bakeoff matrix), wrap in `{run.bakeoff && (...)}`
- If it falls back to loop info, use `run.loop?.X ?? "—"` style

Specifically check:
- Header `crumbs` — currently `["workspace", "runs", urlId]`, fine
- `RunMain` — likely renders `BakeoffDoneCanvas` and `LoopMain`; ensure `BakeoffDoneCanvas` only renders when `run.bakeoff` non-null
- Any `run.bakeoff.status` access

If you find a reference that hard-requires bakeoff and we're in loop_done with no bakeoff, render the existing loop-only frozen view path (the same one used when phase is `loop_done` for a loop that DOES have a bakeoff parent — find that path and reuse).

- [ ] **Step B2.3: Run RunViewer test**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx vitest run src/routes/RunViewer.spec.tsx
```

Expected: PASS both tests.

- [ ] **Step B2.4: Run full test suite**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm test
```

Expected: PASS, no regressions.

- [ ] **Step B2.5: Build**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```

Expected: success.

- [ ] **Step B2.6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma && git add escalon-web/src/routes/RunViewer.tsx escalon-web/src/routes/RunViewer.spec.tsx && git commit -m "fix(runviewer): render loop_done frozen view when bakeoff is null but loop exists"
```

---

## Agent C — Wizard StepInput TSX

### Task C1: Goal selector markup

- [ ] **Step C1.1: Wrap goal buttons in a flex container with class**

File: `escalon-web/src/components/wizard/StepInput.tsx` — lines 42-58 (the goal `<div className="field">` block).

Replace:
```tsx
<div className="field" style={{ marginBottom: 16 }}>
  <span className="field-label">goal</span>
  <div style={{ display: "flex", gap: 8 }}>
    {(["compare", "optimize"] as const).map((g) => (
      <button
        key={g}
        type="button"
        className={`radio-card ${state.goal === g ? "active" : ""}`}
        onClick={() => dispatch({ type: "SET_GOAL", goal: g })}
      >
        {g === "compare" ? "compare models" : "optimize agent"}
      </button>
    ))}
  </div>
</div>
```

With:
```tsx
<div className="field">
  <span className="field-label">goal</span>
  <div className="goal-row">
    {(["compare", "optimize"] as const).map((g) => (
      <button
        key={g}
        type="button"
        className={`radio-card goal-card ${state.goal === g ? "active" : ""}`}
        onClick={() => dispatch({ type: "SET_GOAL", goal: g })}
      >
        {g === "compare" ? "compare models" : "optimize agent"}
      </button>
    ))}
  </div>
</div>
```

### Task C2: Tabs markup — strip inline styles

- [ ] **Step C2.1: Move inline styles to classes**

File: `escalon-web/src/components/wizard/StepInput.tsx` — lines 60-90 (the tabs block).

Replace the tabs `<div role="tablist">` and the inner `<button>` map. Strip ALL inline `style={{ ... }}` from each tab button. Keep `className={\`wizard-tab ${state.source === t.source ? "active" : ""}\`}`. Keep `aria-selected`. Remove the inline `style` on the wrapper too — it gets `wizard-tabs` class only.

```tsx
<div role="tablist" className="wizard-tabs">
  {visibleTabs.map((t) => (
    <button
      key={t.source}
      role="tab"
      type="button"
      aria-selected={state.source === t.source}
      onClick={() => dispatch({ type: "SET_SOURCE", source: t.source })}
      className={`wizard-tab ${state.source === t.source ? "active" : ""}`}
      title={t.sub}
    >
      {t.label}
    </button>
  ))}
</div>
```

(Keep `title={t.sub}` — out of scope for this spec to convert all native title sites.)

### Task C3: Reference agent cards — add archetype glyph + selected state

- [ ] **Step C3.1: Import ARCHETYPE_GLYPH**

File: `escalon-web/src/components/wizard/StepInput.tsx` — top of file.

Find where `ARCHETYPE_GLYPH` is exported. Use this command:

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && grep -rn "ARCHETYPE_GLYPH" src/lib/ src/components/ | head -5
```

Add the import to `StepInput.tsx` matching its location.

- [ ] **Step C3.2: Update reference card rendering**

Find the `CodebasePanel` reference grid (around line 220-240). Replace the card body:

```tsx
{refs.data.agents.map((a) => {
  const selected = state.repo_path === `reference:${a.id}`;
  const glyph = ARCHETYPE_GLYPH[a.archetype as keyof typeof ARCHETYPE_GLYPH] ?? "·";
  return (
    <button
      key={a.id}
      type="button"
      className={`radio-card ${selected ? "selected" : ""}`}
      onClick={() => dispatch({ type: "SET_REPO", repo_path: `reference:${a.id}` })}
    >
      <span className="glyph">{glyph}</span>
      <div className="name">{a.name}</div>
      <div className="desc">{a.archetype}</div>
    </button>
  );
})}
```

- [ ] **Step C3.3: Add section divider above reference grid**

Just before the reference grid `<div className="field">`, add:

```tsx
<hr className="rule-faint" />
```

### Task C4: Footer split + helper text move

- [ ] **Step C4.1: Locate footer**

The "next →" button and "provide repo_url or repo_path" hint live in a parent component (RunsNew or wizard shell), not in `StepInput`. Find it:

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && grep -rn "next →\|wizard-card-foot\|provide repo_url" src/ | head -10
```

- [ ] **Step C4.2: Update footer markup**

In the parent component (likely `src/components/wizard/RunsNew.tsx` or similar):

- Wrap footer in `<div className="wizard-card-foot">` with two slots: `<div className="left">` and `<div className="right">`
- Left slot empty on step 1; later steps show a `← back` ghost button if such logic exists
- Right slot has the "next →" button with intrinsic width
- Move any helper/validation text out of the centered position into a `<p className="wizard-foot-hint">` adjacent to the next button (right slot, above the button)

If the footer is genuinely owned by `StepInput`, do the equivalent inside `StepInput.tsx`.

### Task C5: Verify wizard tests still pass

- [ ] **Step C5.1: Run wizard tests**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npx vitest run src/components/wizard/
```

Expected: PASS — no logic changed, only markup.

- [ ] **Step C5.2: Build**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```

Expected: success.

- [ ] **Step C5.3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma && git add escalon-web/src/components/wizard/ && git commit -m "feat(wizard): polish StepInput markup — goal cards, tabs, refs glyphs, footer"
```

---

## Agent D — All cognition.css edits

### Task D1: HelpHint centering + popover styles

- [ ] **Step D1.1: Fix `.help-hint` centering**

File: `escalon-web/src/design-system/cognition.css` — locate `.help-hint` block (around line 1117-1138).

Replace existing block with:

```css
/* help hint — inline (?) glossary marker, styled portal popover */
.help-hint {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  padding: 0;
  border-radius: 50%;
  border: 1px solid var(--color-border-strong);
  font-family: var(--font-mono);
  font-size: 9px;
  line-height: 1;
  color: var(--color-text-muted);
  cursor: help;
  margin-left: 5px;
  background: transparent;
  vertical-align: middle;
  user-select: none;
  transition: color 0.15s ease, border-color 0.15s ease;
}
.help-hint:hover, .help-hint:focus-visible {
  color: var(--color-accent);
  border-color: var(--color-accent);
  outline: none;
}
```

(Bumped 13px → 14px and added `padding: 0` so the `?` centers reliably.)

- [ ] **Step D1.2: Add `.help-pop` rules**

Append after the `.help-hint` block:

```css
.help-pop {
  position: fixed;
  z-index: 1000;
  max-width: 280px;
  padding: 10px 12px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-strong);
  border-radius: 4px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary);
  pointer-events: none;
  opacity: 0;
  transition: opacity 60ms ease;
}
.help-pop.open { opacity: 1; }
.help-pop .term {
  display: block;
  font-size: 10px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--color-text-muted);
  margin-bottom: 4px;
}
.help-pop .def {
  display: block;
  color: var(--color-text-primary);
}
```

### Task D2: Wizard tab styles

- [ ] **Step D2.1: Add `.wizard-tabs` and `.wizard-tab` rules**

File: same file. Find the `.wizard-card-foot` rule (around line 678) and append after the wizard-related block (search for the end of the wizard-card section, before the next major section):

```css
.wizard-tabs {
  display: flex;
  gap: 6px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 16px;
}
.wizard-tab {
  padding: 12px 18px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: var(--fs-micro);
  letter-spacing: 0.16em;
  text-transform: uppercase;
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease;
}
.wizard-tab:hover { color: var(--color-text-secondary); }
.wizard-tab.active {
  color: var(--color-text-primary);
  border-bottom-color: var(--color-mint);
}
```

### Task D3: Goal card + radio-card active state

- [ ] **Step D3.1: Add `.goal-row` + active state**

Find existing `.radio-card` block (around line 714). Append:

```css
.goal-row {
  display: flex;
  gap: 10px;
}
.goal-card {
  flex: 1;
  min-height: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: var(--fs-body);
  color: var(--color-text-secondary);
}
.radio-card.active {
  border-color: var(--color-mint);
  box-shadow: inset 0 0 0 1px var(--color-mint);
  background: rgba(94, 207, 177, 0.05);
  color: var(--color-text-primary);
}
.radio-card:hover:not(.active):not(.selected) {
  border-color: var(--color-border-hover, var(--color-border-strong));
  color: var(--color-text-primary);
}
.radio-card .glyph {
  display: block;
  font-family: var(--font-mono);
  font-size: 18px;
  color: var(--color-mint);
  margin-bottom: 6px;
  text-align: center;
}
```

(If `--color-border-hover` is not defined, the fallback `--color-border-strong` is used.)

### Task D4: Field label text-transform fix + spacing

- [ ] **Step D4.1: Find conflicting capitalize rules**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && grep -n "text-transform: capitalize" src/design-system/cognition.css
```

If any rule applies `text-transform: capitalize` to ancestors of `.field-label`, override.

- [ ] **Step D4.2: Add scoped lowercase + spacing**

Append:

```css
.wizard-card .field-label {
  text-transform: lowercase;
}
.wizard-card .field {
  gap: 10px;
}
```

### Task D5: Section divider, footer, button disabled state

- [ ] **Step D5.1: Add `.rule-faint`**

Append:

```css
.rule-faint {
  border: 0;
  border-top: 1px solid var(--color-border);
  margin: 8px 0 4px;
  opacity: 0.5;
}
```

- [ ] **Step D5.2: Update `.wizard-card-foot` to flex layout**

Find existing `.wizard-card-foot` (around line 678). Replace with:

```css
.wizard-card-foot {
  padding: 16px 24px;
  border-top: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.wizard-card-foot .left,
.wizard-card-foot .right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.wizard-foot-hint {
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--fs-micro);
  color: var(--color-text-muted);
}
```

(Preserve any other properties the existing `.wizard-card-foot` has — read it first.)

- [ ] **Step D5.3: Add `.btn-primary:disabled`**

Find `.btn-primary` block. Append (or merge if a disabled state exists):

```css
.btn-primary:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  filter: grayscale(0.4);
}
.btn-primary:disabled:hover {
  filter: grayscale(0.4);
}
```

### Task D6: Bump wizard-card-body gap

- [ ] **Step D6.1: Update gap**

Find `.wizard-card-body` rule (line 677). Change `gap: 20px;` to `gap: 28px;`.

### Task D7: Verify CSS

- [ ] **Step D7.1: Build**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```

Expected: success (CSS parses).

- [ ] **Step D7.2: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/gamma && git add escalon-web/src/design-system/cognition.css && git commit -m "style(wizard,helphint): popover styles, ? centering, wizard tabs/cards, footer flex"
```

---

## Final integration

### Task Z: End-to-end verification (single agent, after A-D complete)

- [ ] **Step Z.1: Pull all changes (no-op, all in master), run full test suite**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm test 2>&1 | tail -30
```

Expected: all tests pass.

- [ ] **Step Z.2: Build production bundle**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run build
```

Expected: success.

- [ ] **Step Z.3: Lint**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run lint
```

Expected: no new errors.

- [ ] **Step Z.4: Manual smoke test in dev server**

```bash
cd /Users/jollenshoulddai/Desktop/gamma/escalon-web && npm run dev
```

Visit `http://localhost:5173/runs` (or whatever port). Verify:
- Hover any `?` in column headers → styled popover appears instantly with the term + definition
- `?` glyph is centered in its circle
- Click a past run row → frozen `loop_done` view renders (NOT "run not found")
- Visit `/runs/new` step 1 → goal cards have visible borders + active state, tabs are uppercase + letter-spaced, labels are lowercase, reference cards show archetype glyph, footer is right-aligned

- [ ] **Step Z.5: Final commit if any fixups needed**

```bash
cd /Users/jollenshoulddai/Desktop/gamma && git status
# if anything pending:
git add -A && git commit -m "fix: integration cleanups for wizard polish + helphint + runviewer"
```

---

## Self-review summary

- Spec coverage: HelpHint popover (Task A1-A2 + D1), centering (D1.1), RunViewer gate (B1-B2), goal cards (C1 + D3), tabs (C2 + D2), labels (C3 + D4), spacing (D4.2 + D6), reference cards (C3 + D3), next button (C4 + D5.3), helper text (C4)
- No placeholders; every code step has actual code
- Type/method names consistent: `ARCHETYPE_GLYPH`, `repo_path`, `state.goal`, `state.source`, `useRun`, `run.bakeoff`, `run.loop`, `setOpen`, `coords`
- File ownership clean: A→primitives, B→RunViewer, C→wizard/, D→cognition.css
