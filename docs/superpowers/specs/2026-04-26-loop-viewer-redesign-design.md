# Loop Viewer Redesign — Design Spec

**Date:** 2026-04-26
**Scope:** `/runs/sim/loop` and `/runs/:id` (loop_running phase)
**Status:** Design approved; awaiting implementation plan

## 1. Problem

The current loop viewer surfaces don't match the brand promise. Specifically:

- **Tree visualizer** is invisible (pushed off-screen by `LiveCanvas`'s `sim-bento` consuming all vertical space)
- **Pipeline rail** has inconsistent box widths because text length varies; descriptions overflow into adjacent boxes
- **Metrics banner** is monochrome with no deltas; score CI shows midpoint only
- **Right rail** ships AI-generic patterns: paper links rendered as raw underlined text, "ITER N" badges generic, reflections use a side-stripe border (banned per `DESIGN.md`)
- The whole surface reads "AI-rendered SVG dashboard" — portable to any product, distinctive of none

The redesign target: a workspace that looks like an instrument an engineer would keep on their desk, not a Figma export.

## 2. Goals

- **Make the tree the hero.** It's the artifact of the search; everything else is supporting.
- **Live, not snapshot.** Pulse, sweep, count-up. Per `PRODUCT.md` principle 3.
- **Show the work.** Per-criterion scores, judge votes, paper provenance, evaluator transitions, plateau flags — all visible.
- **Score legibility.** Y-position locked to score, so the spine literally climbs the chart.
- **No AI tells.** No purple glows, no `ease-in`, no generic 3-card grids, no "Acme/Nexus" brand language, no `font-family: Inter`.

## 3. Architecture

### 3.1 Component decomposition

**Canvas (replaces `loop-running-canvas` body):**

1. **Metrics banner** (top, ~96px) — replaces the existing 5-atom strip
2. **Pipeline rail** (under metrics, ~140px) — replaces inline `LiveCanvas` rail
3. **Meta-state bar** (under pipeline, ~80px) — new; eval / rubric / flags
4. **Lineage tree** (hero, vertically scrolling, ~360px viewport) — new
5. **Detail panel** (slides in below tree on click, ~220px) — new

**Right rail:**

1. **Rubric** (top) — exists; refactor for consistent bar coloring + drift line
2. **Event ticker** (middle, new compact) — replaces `LiveCanvas`'s `sim-bento` event-stream
3. **Research notes** (bottom, sectioned) — replaces existing `ResearchNotesRail` styling
   - Reflections — flat card with iter+delta header (no side-stripe)
   - Discoveries — paper card with arxiv pill, venue tag, authority bar, citations, "open ↗"
   - Proposals — amber-bordered CTA with approve/reject buttons inline

### 3.2 New files

- `escalon-web/src/components/viewer/LineageTreeLive.tsx` — score-keyed branching tree
- `escalon-web/src/components/viewer/LineageDetailPanel.tsx` — inline detail panel
- `escalon-web/src/components/viewer/MetaStateBar.tsx` — eval / rubric / flags row strip
- `escalon-web/src/components/viewer/MetricsBoard.tsx` — score / spend / speed groups
- `escalon-web/src/components/viewer/PipelineProgress.tsx` — unified track + active card
- `escalon-web/src/components/viewer/EventTicker.tsx` — compact rail event list
- `escalon-web/src/components/viewer/ResearchNotes/PaperCard.tsx` — paper card variant
- `escalon-web/src/components/viewer/ResearchNotes/ReflectionCard.tsx` — flat reflection card
- `escalon-web/src/components/viewer/ResearchNotes/ProposalCard.tsx` — CTA proposal card
- `escalon-web/src/lib/lineage-layout.ts` — score → y mapping, plateau handling, scroll math (extend existing or new)
- `escalon-web/src/lib/sim-data.ts` — extend mock event sequence with plateau, eval change, rubric evolution

### 3.3 Files to modify

- `escalon-web/src/routes/RunViewerSim.tsx` — restructure body to use new components
- `escalon-web/src/routes/RunViewer.tsx` — same restructure for production path
- `escalon-web/src/design-system/cognition.css` — add tokens for tree primitives, evaluator violet (`--color-eval-changed`), plateau amber tinting

### 3.4 Files removed from the loop_running render path

- `LiveCanvas` is no longer used inside `loop_running` (its pipeline rail and event-stream are reborn as `PipelineProgress` and `EventTicker`); keep `LiveCanvas` for back-compat in other phases or delete if unused after migration.

## 4. Tree visual + behavior

### 4.1 Layout

- Y position keyed to **score**: each unique score occupies one y-row.
- Score gap = 50px between adjacent unique scores. Score 0.73 sits at the top, lower scores descend.
- Tied scores (e.g. plateau where layer N+1 ties layer N) **share the same y row** — spine bus segment between them is purely horizontal (amber-tinted).
- X position keyed to layer: `x = 180 + layer_idx * 200`.
- Per-layer dashed vertical column markers run the full chart height.
- Running variant placeholder y = `min(top_y, prev_spine_y - 12)` — sits above the topmost scored node by ~40px.

### 4.2 Node primitives

Plain rounded rectangles (`rx: 2`). No pin ticks, no pin-1 dots, no via decorations.

| Node type | Box dim | Border | Fill | Labels |
|---|---|---|---|---|
| Spine | 52×28 | mint, 1.5w | surface | ref above, score inside, status tag below |
| Spine selected | same | mint + drop-shadow glow + ring | surface | same |
| Spine plateau | same | amber, 1.2w | surface | same (amber-tinted text) |
| Run | same | accent, 1.5w | accent 6% | same |
| Veto | 32×14 | rose, 1w, dashed `3 2`, opacity 0.55 | surface | **score inside only — no ref label** |
| Root | 44×20 | text-muted, 1w, dashed `3 2` | surface | "P0" above, score inside |

**Vetoed nodes carry score only** (no ref label) so vetoed boxes never visually overlap with adjacent spine text bands. Spine extent ≈ 62px (ref + box + tag); vetoed extent = 14px (box only); 50px gap leaves 13px clear above and below.

### 4.3 Spine bus + traces

- Spine bus: solid mint, 2px, drop-shadow glow. Right-angle bends with horizontal-then-vertical routing through midway columns.
- Plateau segment: amber-tinted spine bus (same primitive, swap color).
- Run-edge: accent, 1.8px, dashed `4 3` from previous spine to running variant.
- Vetoed traces: rose, 0.8px, dashed `2 3`, opacity 0.45. Each trace ends at its vetoed node (self-terminating; no N/C labels).

### 4.4 Lifecycle states

| Trigger event | Visual change |
|---|---|
| `strategy_picked` | Ghost outline appears at its score-y row, label = strategy name, status "queued" |
| `variant_built` | Outline becomes solid; dual pulse rings (accent + mint, phased 0.8s) |
| `variant_scored` | Score number animates in (0 → final, 500ms ease-out, requestAnimationFrame counter) |
| `variant_accepted` | Mint flash + drop-shadow glow 600ms; node sticks to spine |
| `variant_rejected` | Red flash 400ms; fades to 35% opacity ghost-sibling |
| `layer_advanced` | Edge draw to new spine via stroke-dashoffset 700ms |
| `loop_paused` | Spine glow fades to 60%; running pulse stops |

### 4.5 Selection / detail panel

Click any node:

- Selected node gets mint outer ring (30% opacity) + drop-shadow glow.
- Detail panel slides in below tree (300ms, opacity 0→1 + translateY(-12→0), ease-out-quart).
- Detail content (2-column grid):
  - **Left:** strategy header, `→ block` target, rationale (`<p>`), "why this was {accepted/rejected}" line
  - **Right:** per-criterion mini-bars (correctness, style, efficiency), tokens delta, cost delta, judge panel summary (n / mean / std), paper link (`open ↗`)

Click empty space or another node — current panel fades out as new one enters; cross-fade with `filter: blur(2px)` mask during transition.

## 5. Scroll behavior

### 5.1 Two-axis scroll, scrollbars hidden

- `.hscroll` (outer): `overflow-x: auto`, scrollbars hidden via `scrollbar-width: none` / `-ms-overflow-style: none` / `::-webkit-scrollbar { display: none }`.
- `.vscroll` (chart only, between meta-bar and layer-labels): `overflow-y: auto`, scrollbars hidden same way.
- Meta-bar (above) and layer-labels (below) sit outside `.vscroll` so they never scroll vertically with the chart.
- `cursor: grab` on `.hscroll`, `grabbing` on `:active`. Trackpad two-finger swipe and mousewheel-with-shift work natively.
- Left/right gradient fades hint scrollable content; auto-hide when scrolled fully to that edge.

### 5.2 Auto-scroll on new event arrivals

| Trigger | Scroll behavior |
|---|---|
| New layer appended (rightward) | `hscroll.scrollTo({ left: scrollWidth, behavior: 'smooth' })` |
| Spine top y moves up (better score) | `vscroll.scrollTo({ top: max(0, spine_top_y - 60), behavior: 'smooth' })` |

Desired vertical viewport offset for spine top: 60px below `.vscroll` viewport top. As spine climbs (svg_y decreases), `scrollTop` decreases, viewport scrolls "up" to follow — visually the chart scrolls down, exposing the now-higher spine.

## 6. Top meta-state bar

Three rows, all aligned to the chart's layer columns:

| Row | Type | Renders |
|---|---|---|
| EVAL | Segmented bar | Each segment = period one evaluator was active. Color: gray (crowd-avg / baseline), violet (learned / calibrated). Boundary arrow at transition. |
| RUBRIC | Segmented bar | Each segment = period one rubric version was active. Color: muted (v1), mint (v2+). Label includes criteria summary. Boundary arrow at evolution. |
| FLAGS | Discrete badges | Plateau (amber), regression (rose), pause (gray). Sit above the column where the flag fires. |

Bar segments scroll horizontally with the chart but are vertically pinned. As the chart's content extends rightward, eval/rubric segments extend to cover the new columns.

The trigger annotation linking plateau → rubric evolution (the previous "triggered v2" arrow) is **removed** per latest direction.

## 7. Metrics banner — big-board

Replaces the current 5-atom strip with three grouped cards:

| Group | Contents |
|---|---|
| Score | Big number (~30px, mint), `±CI`, delta vs baseline (`+0.16`), 6-bar sparkline of best-by-iter, iter+layer count |
| Spend | Cost + tokens (table-style), cap progress bar (mint→accent gradient), burn rate (`$0.81/iter`) |
| Speed | p50, p95, turns avg (table-style mono) |

Backed by `getLoopMetrics` (existing API). Sparkline data from `score_by_layer` (existing on `LoopListEntry`).

## 8. Pipeline rail — unified progress

- Single 9-column CSS grid; each step is a flex column (`align-items: center`).
- Track: 2px line, mint fill width = `(stage_progress / 8 segments) * full_width`, drop-shadow glow.
- Markers: 16px circles for done/pending; 22px for active (with `box-shadow: 0 0 0 4px accent/18%`).
- Done = mint fill + check; pending = neutral border; active = accent + ring + center step number.
- Step labels below markers (centered in their column, capitalize).
- Active step expands into a "in flight" card below the rail (`step N of 9 · in flight` + step name + full description).

## 9. Right rail

### 9.1 Rubric (existing component, refactor styling)

- All bars mint-colored (current mix of mint + accent is inconsistent).
- Drift indicator footer: `1 version · no drift` or `2 versions · drift +0.04` (mint when positive, rose when regression).

### 9.2 Event ticker (new)

- 3-column grid: `[ts] [glyph] [kind]` per row.
- 220px max-height, vertical scroll, pinned `live` header at top with pulsing accent dot (animation: `pulse-dot 1.2s steps(2) infinite`).
- Most recent event first; auto-scroll to top on new event.
- Glyph color codes by event kind: mint (accept), rose (reject/regression), amber (strategy_picked), accent (variant_built), muted (system).

### 9.3 Research notes (sectioned)

Three subsections, each with its own header + count:

**Reflections** — flat-bordered card (NO side-stripe per `DESIGN.md` ban):
- Header row: `iter N` (accent eyebrow) + `Δ +0.07` (mint pull-right)
- Body: 12.5px sans-serif summary text, key numbers bolded
- Footer: separator line + `next hypothesis` (accent eyebrow) + hypothesis text

**Discoveries** — full paper card:
- Tag row: arxiv pill (`2303.17651`, mint-tinted), venue tag (`NeurIPS '23`, accent), code tag if available
- Title: 13px sans-serif, weight 500
- Authority bar: 3-col grid (label / mint→accent gradient bar / numeric score)
- Excerpt: 11.5px sans-serif, 2-line clamp
- Cite footer: `420 cites · 2 yrs recent · open ↗` (accent for "open ↗")
- Hover: border transitions mint

**Proposals** — amber-bordered CTA:
- Header: glyph + strategy name + amber `pending` pill
- Description (12px sans-serif)
- Foot: effort label + authority score
- Action row: `approve` (primary accent) + `reject` (ghost) buttons

## 10. Animations

All animations respect `prefers-reduced-motion: reduce`. UI animations stay under 300ms per Emil principle.

| Element | Duration | Easing |
|---|---|---|
| Node entry (slide-in from parent) | 300ms | `cubic-bezier(0.22, 1, 0.36, 1)` (ease-out-quart) |
| Edge draw (`stroke-dashoffset`) | 700ms | ease-out-quart |
| Score count-up (rAF counter) | 500ms | ease-out |
| Accept flash (mint glow + ring) | 600ms | ease-out-quart |
| Reject flash + fade-to-ghost | 400ms + 600ms | ease-out-quart |
| Active dual pulse rings | 1.6s loop | ease-out-quart, 0.8s phase offset |
| Stagger reveal on mount | 60ms cascade per layer | ease-out-quart |
| Comet on spine path (3 trailing dots) | 4–6s loop | linear (mpath animateMotion) |
| Detail panel slide-in | 300ms | ease-out-quart |
| Cross-fade between detail panels | 200ms with `filter: blur(2px)` mask | ease |
| Auto-scroll | 380ms | smooth (browser default) |
| Button `:active` | 160ms | ease-out, scale(0.97) |

**Banned:** `ease-in` on any UI element (sluggish first-frame), `transition: all`, `scale(0)` entry, gradient text, default outer-glow `box-shadow`, `transform-origin: center` on popovers (use Radix CSS var).

## 11. Sim data extensions

Extend `sim-data.ts` to include:

- `MOCK_EVENT_HISTORY` — pre-baked events covering `iter_n=1..3` with: strategy_picked → variant_built → variant_scored → variant_accepted/rejected → reflection_emitted → discovery_started/finding/completed → strategy_proposed → layer_advanced.
- `MOCK_EVENT_FUTURE` — events that tick in every 4s: more variants, an evaluator change at `iter_n=4` (`evaluator_degraded` → new evaluator), a plateau at `iter_n=5` (no positive delta), a `rubric_evolved` at `iter_n=6` (triggered by plateau).
- `MOCK_LINEAGE_NODES` — extended to include 5+ spine, 6+ vetoed, 1 running, with realistic scores (organic decimals, not 0.50/0.60/0.70 clichés).
- `MOCK_METRICS` — score CI as real range, baseline reference for delta calc, sparkline data points.

The sim drives the live behaviors of the real components (no separate sim-only render path); production components accept events as props or via react-query, and the sim seeds those.

## 12. Testing

- **Visual regression:** Take screenshots at 4 states — `iter 1 fresh`, `iter 3 with reflection`, `iter 5 plateau`, `iter 6 running`. Diff per PR.
- **Reduced motion:** All animations disabled when `prefers-reduced-motion: reduce`. Verify in CI via Playwright.
- **Keyboard:** Tree node selection reachable via Tab, Enter to open detail panel, Escape to close.
- **Score-y monotonicity:** Unit-test `lineage-layout.ts` — given any score map, output y values are monotonically decreasing in score order, gap >= 50px.
- **Plateau invariant:** Two nodes with identical scores in adjacent layers MUST share y.
- **Scroll behavior:** Playwright test — append 3 layers, verify both `hscroll.scrollLeft === scrollWidth` and `vscroll.scrollTop === max(0, spine_y - 60)` after each.

## 13. Out of scope

- Live deletion of vetoed nodes (vetoed siblings render once, never disappear).
- Loop comparison view (multiple loops side-by-side).
- Per-criterion drill-down beyond the detail panel's mini-bars.
- Mobile responsive (loop viewer is desktop-only per `PRODUCT.md` user context: "1440-1920px monitor").
- Internationalization, RTL, screen-reader exhaustive testing (per `PRODUCT.md` accessibility section: best-effort).

## 14. Open decisions

None. All axes resolved during brainstorming on 2026-04-26:

1. Layout direction → tree-as-hero, event-stream-to-rail (option A)
2. Tree contents → accepted-primary + ghost-siblings (option C)
3. Lifecycle states → 4-state full visibility (option A)
4. Click behavior → inline detail panel below tree (option A)
5. Animation tone → cinematic (option B)
6. Metrics banner → big-board reframe (option C)
7. Pipeline rail → unified progress with active card (option B), grid-aligned
8. Right rail → sectioned with rich treatments (option B)
9. Tree shape → branching, score-keyed y, plateau holds level
10. Node style → plain rounded rects (no PCB IC decorations)
11. Top meta bar → segmented EVAL/RUBRIC + discrete FLAGS, no trigger arrow
12. Scrollbars → invisible but functional both axes; auto-scroll on new layers
