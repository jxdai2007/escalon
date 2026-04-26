# escalon · design system

**Status**: bootstrapped from `escalon-web/src/design-system/cognition.css` (source of truth: this file going forward).
**Aesthetic**: deep navy canvas, blue + mint accents, condensed display sans, ASCII halftone texture, brackets-as-decoration. Lab-instrument / cognition vocabulary.
**Brand voice in UI**: terse, mono-typeset labels, lowercase section heads, technical specificity. No marketing voice. No emoji. No decorative gradient blobs.

---

## 1. Color tokens

### Surfaces (deepest → lightest)
| Token | Hex | Use |
|---|---|---|
| `--color-bg` | `#060a14` | page canvas, body |
| `--color-canvas` | `#08111f` | nested canvas |
| `--color-surface` | `#0d1626` | panel base |
| `--color-surface-2` | `#111c30` | raised surface |
| `--color-surface-hover` | `#16223a` | hover state |
| `--color-border` | `#1a2540` | hairline divider |
| `--color-border-strong` | `#283659` | strong divider, focused |

### Text (4-tier hierarchy)
| Token | Hex | Use |
|---|---|---|
| `--color-text-primary` | `#e6ecfa` | body, headings |
| `--color-text-secondary` | `#9aa9c8` | meta, descriptions |
| `--color-text-muted` | `#5e6e90` | de-emphasized |
| `--color-text-faint` | `#38445f` | placeholder, ghost |

### Accent
| Token | Hex | Use |
|---|---|---|
| `--color-accent` | `#6e88e8` | primary blue, active state |
| `--color-accent-soft` | `#4b69d6` | secondary blue |
| `--color-accent-deep` | `#2a3d8a` | gradient base |
| `--color-accent-glow` | `rgba(110,136,232,0.28)` | focus glow |

### Mint (success / positive delta)
| Token | Hex | Use |
|---|---|---|
| `--color-mint` | `#5ecfb1` | accepted, link |
| `--color-mint-soft` | `rgba(94,207,177,0.18)` | mint surface |
| `--color-link` | `#5ecfb1` | hyperlinks (visited differs — see §6) |

### Status
| Token | Hex | Use |
|---|---|---|
| `--color-status-running` | `#f0b86c` | amber, in-progress |
| `--color-status-rejected` | `#ff6b8a` | rose, failure |
| `--color-status-accepted` | `#5ecfb1` | mint, success |
| `--color-status-plateau` | `#f0b86c` | amber |
| `--color-status-halted` | `#5e6e90` | grey |
| `--color-status-user` | `#c8a8ff` | violet, user-driven |
| `--color-status-forbidden` | `#d97757` | terracotta, vetoed strategy |
| `--color-status-forbidden-bg` | `rgba(217,119,87,0.08)` | tinted bg for forbidden callout |
| `--color-status-conditional` | `#d9a957` | amber-yellow, conditional safety |

**Rule**: never introduce new colors outside this palette. New status types extend status-* family.

---

## 2. Typography

### Type stacks
| Token | Stack | Use |
|---|---|---|
| `--font-mono` | `JetBrains Mono, IBM Plex Mono, ui-monospace, monospace` | labels, kickers, codes, data |
| `--font-sans` | `IBM Plex Sans, ui-sans-serif, system-ui, sans-serif` | body |
| `--font-display` | `IBM Plex Sans Condensed, IBM Plex Sans, sans-serif` | brand mark, marquee headings |

**Rule**: never use `system-ui` or `-apple-system` as primary display. Plex must be loaded.

### Type scale (`--fs-*`)
| Token | px | Use |
|---|---|---|
| `--fs-micro` | 12 | tiny labels, kickers, ts |
| `--fs-tiny` | 13 | tertiary meta |
| `--fs-small` | 14 | secondary body |
| `--fs-body` | 15 | primary body |
| `--fs-lg` | 17 | section heads |
| `--fs-xl` | 22 | screen heads |

**Body min**: 15px. Never go below `--fs-small` (14px) for content; mono labels can drop to micro.
**Line height**: 1.5 body, 1.3-1.4 dense lists, 1 monospace single-line.
**Letter-spacing**: 0.06-0.22em for uppercase mono labels, normal otherwise.

---

## 3. Spacing scale

Canonical 4px-based scale. All padding/gap/margin values must come from here:

| Token | px | Use |
|---|---|---|
| `--sp-1` | 4 | hairline gap |
| `--sp-2` | 8 | tight gap |
| `--sp-3` | 12 | default gap |
| `--sp-4` | 16 | section gap |
| `--sp-5` | 20 | container padding |
| `--sp-6` | 24 | page padding |
| `--sp-8` | 32 | major section gap |
| `--sp-12` | 48 | hero / page rhythm |

**Note**: existing `cognition.css` uses irregular values (6/10/14/18/22) — polish pass canonicalizes to this scale.

---

## 4. Radius

| px | Use |
|---|---|
| 2 | buttons, inputs, sidebar items (default) |
| 3 | small chips, scrollbar thumbs |
| 4 | panels, cards |
| 6 | toast |
| 50% | dots, avatars |

**No bubbly radii** (>8px). The aesthetic is technical, not friendly.

---

## 5. Motion

| Pattern | Duration | Easing | Use |
|---|---|---|---|
| micro state | 0.15s | `ease` (default) | hover, focus |
| transition | 0.2-0.3s | `ease-out` | enter, layout shift |
| pulse | 1.0-1.6s loop | `ease-out infinite` | running indicator |
| blink | 1s steps | terminal cursor | streaming |
| toast-in | 0.3s | `ease-out` | toast enter |

**Rule**: motion serves hierarchy or atmosphere only. No decorative bounces. No spring overshoots. No parallax. Respect `prefers-reduced-motion`.

---

## 6. Components (vocabulary)

### Buttons
- `btn-primary` — light fill on dark, mono uppercase, 11px, letter-spacing 0.06em, 2px radius. CTA.
- `btn-ghost` — transparent, 1px border, mono uppercase 10px, letter-spacing 0.08em. Secondary.

### Panels
- `.sim-panel` — 1px border, 4px radius, header with mono uppercase title + faint kicker. Default layout primitive.
- Section heads: 10px mono uppercase, 0.06em letter-spacing.

### Sidebar
- 220-248px wide, dark `#050810` (deeper than canvas).
- Items: 11px mono, 2px radius, 4px-glow accent bar on active.

### Tags / chips
- 2-3px radius, mono micro, letter-spacing 0.08em.

### Status dots
- 6-8px circle, status color, optional outer ring `box-shadow: 0 0 0 2px <color>/18%`.

---

## 7. Layout

| Token | px | Use |
|---|---|---|
| `--sidebar-w` | 220 (small) / 248 (≥1500) | left rail |
| `--right-rail-w` | 340 | optional right context |
| `--header-h` | 48 (small) / 60 (≥1500) | app header |

### Breakpoints (TBD in polish — currently only @1500 exists)
- `< 768` mobile (TODO: not yet supported)
- `768-1199` tablet (TODO: not yet supported)
- `1200-1499` desktop default
- `≥ 1500` large — type up-scaled, padding up-scaled

---

## 8. Anti-patterns (banned)

1. Purple gradient backgrounds (decorative, not status).
2. 3-column SaaS feature grids (icon-circle + bold title + 2-line desc).
3. Centered-everything hero copy.
4. Decorative blobs / wavy SVG dividers / floating circles.
5. Emoji as design elements.
6. Colored left-border on cards (`border-left: 3px solid <accent>`) — reserved for active sidebar item only.
7. Generic "Welcome to escalon" hero copy.
8. Cookie-cutter section rhythm (hero → 3 features → testimonials → CTA).
9. system-ui / -apple-system as primary display font.
10. Cards used as decoration, not interaction.

---

## 9. Voice & copy

- All caps mono labels: section heads, kickers, status, units.
- Lowercase sentence case: body, descriptions.
- Use technical specificity ("μ = 0.550", "5/5 samples", "Δ=+0.130"), never marketing prose.
- No exclamation points. No "amazing/seamless/powerful". Verbs over adjectives.
- Empty states: warmth + concrete primary action + one-line context. Never "No items found.".

---

## 10. Accessibility (target)

- WCAG AA: contrast ≥ 4.5 for body text, ≥ 3 for large text. (Audit in polish pass.)
- Touch targets ≥ 44px. Pointer targets ≥ 24px.
- Focus visible: `outline: 2px solid var(--color-accent); outline-offset: 2px`. (Currently inconsistent — fix in polish.)
- Keyboard nav: every clickable reachable via Tab, every menu via arrows.
- Visited links: must differ from unvisited — current `--color-link` is mint; visited TBD.
- `prefers-reduced-motion`: pulse/blink/toast-in disabled or shortened.

---

## 11. File locations

- Tokens: `escalon-web/src/design-system/cognition.css` `:root` block (lines 18-56) + readable.css scale (`--fs-*`).
- Global resets: `escalon-web/src/design-system/global.css`.
- Component CSS: inline in `cognition.css` (1612 lines). **Polish pass should split into named files**.

---

## 12. Open decisions (resolved during polish review)

See `docs/ui-polish-plan.md`.
