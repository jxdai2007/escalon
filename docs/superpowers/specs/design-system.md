# escalon Design System — Claude Design Handoff

**Status:** STARTER (fill in with scraped Modal reference + actual palette)
**Target consumer:** Claude Design + teammate building `escalon-web/`
**Related spec:** `2026-04-24-dashboard-ui-design.md`

---

## Aesthetic reference

Base aesthetic: **Modal Labs** (modal.com).

**Why Modal:**
- Monospace-forward type (reads "autoresearch log")
- Warm near-black (#0e0e0e-ish, not cold #09090b)
- Bright near-lime accent (not Tailwind emerald)
- Pragmatic, not decorative (looks like "developers shipped this")
- Subtle gradients only on hover, not decorative

**Reference screenshots to grab (via Firecrawl):**

```
firecrawl scrape modal.com --format html,screenshot
firecrawl scrape modal.com/blog --format html,screenshot
firecrawl scrape modal.com/docs --format html,screenshot
```

Save to `refs/modal-*.png` and reference in handoff to Claude Design.

---

## Tokens (exposed as CSS vars in `escalon-web/src/design-system/tokens.css`)

See the live `tokens.css` — already seeded with Modal-inspired values. Adjust after scraping exact Modal hex values:

- bg / surface / border / text-primary / text-secondary / text-muted
- accent + accent-fg
- status-accepted / rejected / running / user / codegen / regression

**Typography:**
- `--font-mono: JetBrains Mono, IBM Plex Mono, ui-monospace` (free substitute for Modal's paid Söhne Mono)
- `--font-sans: Inter, ui-sans-serif` (adequate substitute for Söhne)

**Type scale:**
- H1: 32px mono weight 500
- H2: 18px mono weight 500
- Body: 14px sans weight 400
- Label: 11px mono uppercase tracking-wider

---

## Component specs (Claude Design — build these per spec §3, §4, §5, §6)

**Sidebar** (240px fixed):
- Logo + tagline
- "+ New Loop" button (accent bg, black text)
- "Recent" label + 5 rows (status dot + mono name + secondary line)
- Active loop = accent-green left border
- "view all →" link

**Header** (56px):
- Route-specific: loop name+status+controls | loops+filters | wizard step indicator

**LineageTree** (React Flow):
- Top-down orientation
- Nodes: 140×52 rounded box w/ status dot + id + strategy + delta + score
- Accepted spine: thick bright accent-green edges
- Rejected: thin muted edges
- Pan/zoom + fit-to-view

**NodeDetailPanel** (420px slide-in right):
- Strategy/target/layer/source meta
- Delta/score/per-criterion
- Rationale, diff, worst-failing-examples (rejected only), regression banner (if applicable)
- Retry CTA opens directive form pre-filled

**Wizard (3 steps, max-w 640px):**
- Step 1: agent picker (radio + reference dropdown OR paste textarea)
- Step 2: dataset match cards OR 5-row input form
- Step 3: budget preset radio + custom override + review card + "start loop" CTA

**Sparkline** (80×20 SVG polyline):
- Green if improving (last > first), muted if not

---

## Anti-patterns (DO NOT — paste verbatim into Claude Design)

- Do NOT use Tailwind default zinc/slate — always use warm neutrals from tokens.css
- Do NOT use Inter for headlines — headlines are MONO (JetBrains Mono)
- Do NOT use emerald-500 or blue-500 — use `var(--color-accent)` only
- Do NOT use default shadcn/ui components unchanged — override with tokens
- Do NOT use glassmorphism, gradient buttons, or motion/animations on load
- Do NOT center everything — left-align content to sidebar, asymmetric where possible
- Do NOT use stock lucide icons for primary surfaces — icons are secondary
- Do NOT pad everything with p-6 — whitespace is opinionated per surface
- Do NOT use dashboard-metric-cards (big number + trend arrow bloat)

**Do:**
- Use existing tokens via `var(--color-*)` or extended Tailwind classes (`bg-bg`, `text-text-primary`, `bg-accent`)
- Use existing `.status-dot.<state>` classes from `global.css`
- Use mono font for all data + code + ids; sans for prose
- Small-caps uppercase labels (`text-[11px] uppercase tracking-wider text-text-secondary`)
- Bordered but not shadowed cards (`border border-border bg-surface`)
- Generous top whitespace before h2/h3

---

## File structure Claude Design fills

```
escalon-web/src/
├── routes/
│   ├── LoopList.tsx          # TODO marker inside
│   ├── LoopViewer.tsx        # TODO marker
│   └── NewLoop.tsx           # TODO marker
└── components/
    ├── Sidebar.tsx           # partial (data wiring done), TODO for final layout
    ├── Header.tsx            # stub
    ├── LineageTree.tsx       # stub (React Flow integration)
    ├── NodeDetailPanel.tsx   # stub
    ├── EventLog.tsx          # stub
    ├── CurrentBestCard.tsx   # stub
    ├── DirectiveForm.tsx     # stub
    ├── Sparkline.tsx         # stub
    └── wizard/
        ├── Step1Agent.tsx    # stub
        ├── Step2EvalData.tsx # stub
        └── Step3Budget.tsx   # stub
```

Each file has a `TODO(claude-design)` JSDoc at the top describing exactly what to render. Prop interfaces are LOCKED — Claude Design should not change them. Data fetching / state wiring is pre-implemented; Claude Design is filling in JSX + Tailwind classes.

---

## Handoff checklist for teammate

1. Scrape Modal for exact palette/type (Firecrawl + refs/)
2. Update `escalon-web/src/design-system/tokens.css` with scraped hex values
3. Run `cd escalon-web && npm run dev` — backend at :8000, frontend at :5173
4. Open `http://localhost:5173/` — placeholder UI loads
5. Feed Claude Design: this doc + one ref screenshot + one file at a time
6. Iterate on each component with visual verification in browser
