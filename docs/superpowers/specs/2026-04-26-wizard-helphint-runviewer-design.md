# Wizard polish + HelpHint popover + RunViewer gate fix

**Date:** 2026-04-26
**Scope:** UI bug fixes, no behavior/architecture changes
**Out of scope:** Bakeoff→Loop chaining (separate spec), other wizard steps, other `title=` call sites

---

## 1. HelpHint styled popover

### Problem

`src/components/primitives.tsx:94-103` renders the `?` glossary marker but
delegates the explanation to the native HTML `title={def}` attribute. The
browser's built-in tooltip:

- Appears after a ~700ms hover delay
- Renders unstyled (OS-dependent font, beige/yellow background)
- Disappears on any movement
- Cannot be styled to match design tokens

Visible across `RunsList` column headers (`archetype`, `status`, `baseline → best`,
`Δ`, `iter`, `started`, `trend`) and the `avg uplift` stat.

The `?` glyph is also visually off-center inside its 13px circle due to font
metrics + `vertical-align: 1px` correction in `cognition.css:1133`.

### Solution

Replace `HelpHint` with a React-controlled hover/focus popover.

**Component (`src/components/primitives.tsx`):**

- Wrapper `<span class="help-hint" tabIndex={0}>` (or `<button>` for proper a11y)
- React state `open: boolean` controls popover visibility
- Open on `mouseenter` and `focus`
- Close on `mouseleave` (after ~80ms grace), `blur`, `Escape`
- Popover rendered via `createPortal` to `document.body` so it escapes
  `<th>`/table `overflow` clipping
- Position computed from anchor `getBoundingClientRect()`:
  - Default: above the `?`, centered horizontally
  - Flip below if `top - 8px - popoverHeight < 0`
  - Clamp horizontal so popover stays in viewport with 8px margin
- `aria-describedby` links anchor to popover; popover has `role="tooltip"`
- Drops the `title={def}` attribute entirely (no double tooltip)

**`?` glyph centering (`src/design-system/cognition.css:1118-1138`):**

- Add `line-height: 1`
- Replace `vertical-align: 1px` with `vertical-align: middle` on the wrapper
- Use a small inline-flex layout that centers the glyph regardless of font metrics

**Popover styles (new in `cognition.css`):**

```
.help-pop {
  position: fixed;
  z-index: 1000;
  max-width: 280px;
  padding: 10px 12px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-strong);
  border-radius: 4px;
  box-shadow: 0 8px 24px rgba(0,0,0,0.4);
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
.help-pop .def { color: var(--color-text-primary); }
```

### Tests

- Existing rendering tests for `HelpHint` updated
- New: hover opens, focus opens, blur closes, mouse-leave closes after grace,
  Escape closes
- New: position flips when anchor is near top edge of viewport
- Visual: `?` glyph visually centered (manual)

### Out of scope

Other components that use native `title=` (`Kbd`, `Sidebar.NavItem`,
`StepInput` tabs, `Matrix` headers, `RunViewer` resume button). They keep the
native tooltip until a separate sweep is requested.

---

## 2. RunViewer "run not found" gate fix

### Problem

`src/routes/RunViewer.tsx:97` gates render with:

```ts
if (run.error || !run.bakeoff) { /* show "run not found" */ }
```

`useRun` (`src/lib/run-entity.ts:54-138`) supports a loop-only path:

1. `getBakeoff(urlId)` 404s
2. Falls back to `getLoop(urlId)`, succeeds
3. Resolves `ids.kind = "loop"`
4. Tries to fetch canonical bakeoff via `loop.bakeoff_id`
5. If `loop.bakeoff_id` is null OR canonical fetch is racing,
   `bakeoff` stays null

Result: `run.error` is null, `run.loop` is set, `run.phase` is `"loop_done"`,
but the gate fails the `!run.bakeoff` check and renders "run not found"
instead of the frozen loop_done view.

This always reproduces for past loops opened from `RunsList`/`RunsHistory`
when the loop has no parent bakeoff (current `optimize` flow creates loops
without bakeoffs).

### Solution

Relax the gate in `RunViewer.tsx:97`:

```ts
if (run.error || (!run.bakeoff && !run.loop)) { /* show "run not found" */ }
```

Render the existing `loop_done` frozen view path when only `loop` is present.

### Downstream check

`RunMain` and `BakeoffDoneCanvas` may currently assume `run.bakeoff` is
non-null. Audit `src/routes/RunViewer.tsx:140-300` and guard sub-views that
render bakeoff-specific content; show loop-only equivalents (or hide
bakeoff-only sections gracefully).

### Tests

- New: `RunViewer` renders `loop_done` view when `useRun` returns
  `{ bakeoff: null, loop: <loop>, phase: "loop_done", error: null }`
- Existing tests for bakeoff path still pass

---

## 3. Wizard StepInput styling pass

### Problem

The "provide your input" wizard step (`src/components/wizard/StepInput.tsx`)
has multiple visual regressions:

- **Goal selector** (`compare models` / `optimize agent`) renders as flat
  dark rectangles with barely-visible text and no clear active state
- **Tabs** (`UPLOAD AGENT` / `PASTE TASKS` / `DESCRIBE IN WORDS` /
  `PASTE AGENT SPEC`) are rendered TitleCase in the browser despite the
  source being lowercase — a stray `text-transform` is leaking through, OR
  the inline styles are inconsistent
- **Field labels** (`Repo Url`, `Or Local Path`, `Or Pick A Reference Agent`)
  render TitleCase for the same reason; visual rhythm is broken
- **Spacing** between label and input is too tight; sections blend together
- **Reference agent cards** lack archetype glyphs and hover/selected feedback
- **Next button** is a full-width gray rectangle; disabled state too prominent
- **Helper text** "provide repo_url or repo_path" floats as a bare grey line
  below the button

### Solution

#### 3.1 Goal selector

In `cognition.css` (around the existing `.radio-card` rules at line 714-738):

- `.field` containing the goal buttons gets a wrapper div with `display: flex; gap: 10px`
- `.radio-card` used as goal button gets `flex: 1; min-height: 56px;
  display: flex; align-items: center; justify-content: center`
- Inactive: `1px solid var(--color-border-strong)`, text
  `var(--color-text-secondary)`
- `.radio-card.active`: mint border, `box-shadow: inset 0 0 0 1px var(--color-mint)`,
  bg `rgba(94,207,177,0.05)`, text `var(--color-text-primary)`
- Hover on inactive: border → `var(--color-border-hover)`, text →
  `var(--color-text-primary)`

#### 3.2 Tabs

`.wizard-tab` (currently inline-styled in `StepInput.tsx:64-79`):

- Move inline styles to `.wizard-tab` class in `cognition.css`
- Padding `12px 18px`
- `font-size: var(--fs-micro); letter-spacing: 0.16em; text-transform: uppercase`
- Inactive: `color: var(--color-text-muted)`
- Active: `color: var(--color-text-primary)`, mint underline
- Hover (inactive): color → secondary
- The `border-bottom: 1px solid var(--color-border)` belongs on `.wizard-tabs`
  parent, not each button

#### 3.3 Field labels

Find the source of the TitleCase rendering:

- Audit `cognition.css` for `text-transform: capitalize` on any ancestor of
  `.field-label`
- Force `.wizard-card .field-label { text-transform: lowercase; }` to ensure
  the lowercase + letter-spaced terminal aesthetic
- Add `margin-bottom: 8px` between `.field-label` and the following input/control
  (currently `.field` uses `gap: 6px` from `cognition.css:685` — bump to 10px)

#### 3.4 Section rhythm

- `.wizard-card-body` gap 20px → 28px
- Insert `<hr class="rule-faint">` above the "or pick a reference agent" field
  in `CodebasePanel` to break input methods from reference picker
- Add `.rule-faint { border: 0; border-top: 1px solid var(--color-border);
  margin: 8px 0 4px; opacity: 0.5; }` if it doesn't exist

#### 3.5 Reference agent cards

In `CodebasePanel`'s `.radio-card` map:

- Add archetype glyph above name, using existing `ARCHETYPE_GLYPH` map (look up by `a.archetype`)
- Layout: `.radio-card .glyph` (top, mint, 18px) → `.name` (mono, primary) →
  `.desc` (muted)
- Selected state via `.radio-card.selected` (already styled in `cognition.css:743-752`)
  — wire `state.repo_path === \`reference:${a.id}\`` to the `selected` class
- Hover: bg → `var(--color-bg-elevated-2)`

#### 3.6 Next button

`.btn-primary:disabled`:

- `opacity: 0.4`
- `cursor: not-allowed`
- No hover effect
- Active state stays mint bg + dark text

The button should NOT be the full container width. Use a footer layout
that supports back/next on later steps:

- `.wizard-card-foot` becomes `display: flex; justify-content: space-between`
- On step 1, left slot is empty (or shows a subtle helper); right slot is
  intrinsic-width "next →" button
- On later steps, left slot gets a `← back` ghost button

If a back-on-step-1 affordance is desired (e.g., to exit the wizard), keep
it as a future change — out of scope for this spec.

#### 3.7 Helper text

The bare "provide repo_url or repo_path" line is a validation message.

- Move into the wizard footer as `<p class="wizard-foot-hint">` with a
  warning glyph and muted color
- Show only when validation fails AND the user has attempted to advance
  (or passed the relevant input)

### Tests

- Existing `wizard-state-unified.spec.ts` and `wizard-state.spec.ts` pass
  unchanged (no logic change)
- Manual visual check in browser at `/runs/new` step 1
- Active state is keyboard-focusable

### Out of scope

- Other wizard steps (`StepConfirm`, `StepRubric`, `StepCalibrate`)
- Bakeoff→Loop flow change
- Backend changes

---

## Files touched

- `src/components/primitives.tsx` — replace `HelpHint`, possibly add
  `<HelpPopover>` sub-component
- `src/components/wizard/StepInput.tsx` — wizard markup tweaks, archetype
  glyphs, helper text move, footer split
- `src/routes/RunViewer.tsx` — relax gate, audit downstream sub-views for
  null `bakeoff`
- `src/design-system/cognition.css` — `.help-pop` styles, `.help-hint`
  centering fix, `.wizard-tab` rules, `.radio-card` active state,
  `.btn-primary:disabled`, `.rule-faint`, label `text-transform` fix
- `src/components/primitives.spec.ts` (new or extended) — popover behavior
- `src/routes/RunViewer.spec.tsx` (new or extended) — loop-only render

## Risks

- `createPortal` to `document.body` may interact with React Query Devtools
  or modal portals — verify popover z-index + cleanup on unmount
- Centering the `?` may regress in non-mono fallback fonts — test with
  system font stack
- Reading `getBoundingClientRect` on every open is fine but on resize/scroll
  the popover must reposition or close (close on scroll is simpler)
- Audit of `RunViewer` sub-views may reveal more `bakeoff!` assumptions than
  expected; budget time for guarding

## Acceptance criteria

- All `?` glyphs in `RunsList` column headers show a styled popover on hover
  with the correct definition
- `?` glyph is visually centered in the circle
- Opening a past run (loop with no bakeoff) renders the `loop_done` frozen
  view, not "run not found"
- Wizard step 1 looks intentionally designed: clear active states, consistent
  lowercase labels, balanced spacing, distinct next button states
