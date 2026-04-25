# gamma-web · UI polish plan

**Owner**: jxdai · **Branch**: `feat/bakeoff` · **Started**: 2026-04-24
**Source of truth for design system**: `/DESIGN.md` (root) · bootstrapped from `cognition.css`.
**Status**: under `/plan-design-review` — awaiting visual mockup phase.

---

## 0. Goal (one sentence)

Bring all 9 routes of `gamma-web` to ship-quality polish — intentional information hierarchy, complete interaction states, reusable token system, AA accessibility, and zero AI-slop patterns — without changing the lab/cognition aesthetic.

## 1. Scope

### In scope
- 9 routes: `/loops` (LoopList), `/loops/new` (NewLoop), `/loops/:id` (LoopViewer), `/sim/:agentId` (RunSim), `/runs`, `/strategies`, `/rubrics`, `/agents`, `/bakeoff` *(if wired)*.
- Components: `Sidebar`, `AppHeader`, `Toast`, `NodeDetailPanel`, `CouncilHistogram`, `primitives.tsx`, `bakeoff/*` (4 files).
- Tokens: canonicalize spacing scale (currently irregular), formalize motion language, lock type scale, audit color usage.
- Interaction states: loading / empty / error / success / partial — for every screen + component.
- Accessibility: WCAG AA contrast, focus rings, keyboard nav, touch targets, reduced motion, visited-link distinction.
- Responsive: define behavior at `<1500` and `≥1500` breakpoints (only one currently exists).
- Refactor: split `cognition.css` (1612 lines) into per-domain files (`tokens.css`, `layout.css`, `components.css`, `sim.css`, `viewer.css`).

### NOT in scope (deferred — rationale below)
- Brand redesign, logo/wordmark change → identity is locked, this is polish only.
- Light mode → product is dark-mode native; light mode is post-launch.
- Mobile-first rewrite (<768px) → desktop is current target audience; mobile shipped after.
- Replacing React 18 / Vite / RR6 / TanStack Query / Zustand stack → working, not the bottleneck.
- New routes / new features → polish only, no scope creep.
- i18n → future.

### Open scope decisions (resolved during review)
- Do we generate fresh creative variants per route via the gstack designer, or polish-from-current?
- Does `/bakeoff` ship in this PR or behind a flag?

## 2. Acceptance gates (every route must pass)

1. **IA**: primary/secondary/tertiary content hierarchy explicit. Trunk test passes.
2. **States**: loading + empty + error + success + partial all specified and rendered.
3. **A11y**: contrast AA, visible focus, keyboard reachable, ≥44px touch targets, `prefers-reduced-motion` honored.
4. **Responsive**: layout intentional at `<1500` and `≥1500`. No "stacked on mobile" hand-wave.
5. **Anti-pattern check**: zero items from DESIGN.md §8.
6. **Token discipline**: every value comes from DESIGN.md tokens. No raw hex outside `:root`.

## 3. Per-route review state

| Route | IA | States | Journey | Slop | DesignSys | Resp+A11y | Decisions |
|---|---|---|---|---|---|---|---|
| `/loops` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/loops/new` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/loops/:id` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/sim/:agentId` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/runs` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/strategies` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/rubrics` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/agents` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |
| `/bakeoff` | tbd | tbd | tbd | tbd | tbd | tbd | tbd |

Cells filled in after each pass with `N/10 → M/10`.

## 4. Approved mockups

(Filled during Step 0.5 of `/plan-design-review`.)

| Screen | Mockup path | Direction | Notes |
|---|---|---|---|

## 5. Known issues already fixed in-session

- `cognition.css:926` — `.app-root` selector dead → renamed `.app` rule with `display:flex; height:100vh`.
- `cognition.css:1112` — `.sim-grid` row unbounded → added `grid-template-rows: minmax(0, 1fr)` (later removed in favor of page-level scroll).
- `cognition.css:1020` — `.main` overflow:hidden → switched to `overflow-y: auto` for page scroll.
- `.main > * { flex-shrink: 0 }` — prevents flex-column children from being squeezed when total content > viewport.
- `.sim-panel.fill { height: min(70vh, 640px); position: sticky; top: 12px }` — event stream bounded + sticky.

## 6. Review log

(Filled during `/plan-design-review` passes.)

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Codex Review | `/codex review` | Independent 2nd opinion | 0 | — | — |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 0 | — | — |
| Design Review | `/plan-design-review` | UI/UX gaps | in-progress | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

**UNRESOLVED**: TBD
**VERDICT**: design review in progress — no shipping gate yet.
