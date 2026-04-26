# Product

## Register

product

## Users

ML engineers and agent developers building, evaluating, and improving LLM-based agents. Their context: sitting at a 1440-1920px monitor in a dev workflow, often on a second screen alongside an editor or a notebook. Frequently mid-flight — an experiment is running, or they're triaging why an agent is stuck. The workflow is exploratory: drop in an agent, look at how it fails, pick a strategy, run it, come back to compare. Short term, the audience also includes hackathon judges and technical observers reviewing demos, so the live view (RunSim) needs to read clearly from a few feet away.

The job-to-be-done: *give us your agent, see specifically how it fails at the component level, get optimization strategies the system has reason to believe will help, run them, ship the winner.* The user is not picking strategies blindly; they're auditing the system's reasoning at every step.

## Product Purpose

escalon is an architecture-aware meta-optimizer for LLM agents. Drop in any agent (code or trace), it classifies the archetype (solo / multi-agent / tool-heavy / RAG-heavy / hybrid), diagnoses where it's failing at the block level, vetoes inappropriate strategies via a meta-selector, picks 2-3 most-likely-to-win optimizations from a strategy library, runs them in parallel against a task-appropriate rubric scored by a judge panel (PoLL + MT-Bench hybrid), and returns the winner with full lineage.

The novelty: nobody else routes across optimizer *families* based on architecture inspection. DSPy applies bootstrap few-shot universally. TextGrad needs a user-defined graph. OPRO/PromptBreeder evolve prompts blindly. JudgeFlow fixes block-level blame but applies a single optimizer. escalon picks the *method class* itself.

Success looks like: an engineer drops in an underperforming agent, watches the pipeline reason through diagnosis → veto → pick → tournament → winner, accepts (or overrides via directive) the recommendation, exports the improved agent, and trusts what they got because they saw every decision with its provenance.

## Brand Personality

**Lab-instrument, technical, calm.**

The interface should feel like a scientific instrument panel: every reading has a unit, every status has a precise meaning, every control has a defined effect. Linear x Observable Plot x oscilloscope. Trust is built through specificity, not through reassurance. The voice doesn't sell, it reports. Numbers tick, dots pulse for things in motion, hairlines divide what doesn't belong together. Calm means no urgency theatre — no red banners screaming, no exclamations, no "powered by AI" badges. The product earns confidence by showing the work.

Existing voice rules live in `DESIGN.md §9` — terse, lowercase body, mono uppercase labels for sections/units/status, technical specificity ("μ = 0.550", "Δ=+0.130", "5/5 samples"), no exclamation, no marketing prose, no emoji.

## Anti-references

The interface must not look or feel like any of the following. Each is explicitly rejected.

- **Generic SaaS dashboard** — no purple-blue gradient hero, no 3-column equal feature grid as the homepage, no "powered by AI" badge, no centered CTA on a white rounded card. No "Welcome to escalon, here's your dashboard" copy. No emoji as section icons. No icon-in-circle + bold title + 2-line description triplet.
- **AI-product clichés** — no magic-wand iconography, no "Ask anything" shimmer input as the default surface, no chat bubbles dropped into product UI, no sparkle emoji, no "✨ AI-powered" labels. The system *is* AI; saying so is throat-clearing.
- **Crypto / Web3 aesthetic** — no neon-on-pure-black, no fluorescent gradients, no holographic foil, no "futuristic" grid backgrounds, no glowing borders that don't communicate state.
- **Notion-clone / consumer-friendly** — no rounded-cuddly cards everywhere, no emoji as section icons, no soft pastels, no "Welcome to your workspace" copy, no "👋 Let's get started" empty states.

## Design Principles

Five principles that apply to every design decision. When two principles conflict, earlier wins.

1. **Show the work.** escalon's value is making optimization legible. Every screen should make the system's reasoning visible — block-blame percentages, selector vetoes with citations, judge votes with split detection, variant tournaments with sparklines. Hiding computation behind a "Run" button and a result is the failure mode. If the user can't trace a decision back to the inputs, the design has lost its job.

2. **Specificity over vibes.** Every metric has a number. Every status has a precise meaning. Replace "good progress" with "μ = 0.550 → 0.696, Δ = +0.146." Replace "loading…" with what's loading and how far. Replace "no items found" with what would be there and how to put it there. The user is technical; rounding to "nice" is condescending.

3. **Live, not snapshot.** Agents run pipelines that emit events. The UI is a live instrument, not a refreshed report. Pulse on what's running. Stream events, don't poll. When a value changes, animate the change so the eye catches it. When nothing is happening, the interface is calm — but when something is, it's visibly alive.

4. **Subordinate identity to utility.** Brand expression earns its space only when it serves orientation. The sidebar mark, the brackets-as-decoration vocabulary, the ASCII halftone hero on /loops — these are anchors for an engineer in flow, not assertions of identity. Workspace dominance over identity dominance, always. The marketing-feeling hero on /loops should never push KPIs or tables off screen.

5. **Trust through traceability.** Every output the system produces (winner, accepted variant, judge vote, vetoed strategy) shows its provenance one click away. Why did selector pick prompt-rewrite? Click → see allowed/vetoed list with paper citations. Why did this variant win? Click → see judge votes per criterion with confidence intervals. The product's claim is "trust the recommendation"; the design has to earn that.

## Accessibility & Inclusion

**Best-effort, no formal compliance target.** Polish for accessibility where it doesn't slow shipping, but no WCAG audit gate.

In practice this means:

- Body text contrast ≥ 4.5 against bg (current `--color-text-primary` #e6ecfa on #060a14 = ~14:1, comfortable; `--color-text-muted` #5e6e90 needs verification).
- Visible focus rings on every interactive (currently inconsistent — fix in polish pass).
- Keyboard reachable: every clickable via Tab, every panel toggle via space/enter, every menu via arrows.
- `prefers-reduced-motion` honored: disable pulse / blink / toast-in for users who set it.
- Color is never the only signal — status uses dot + label, not just hue (already largely the case).

What we are NOT committing to in this phase: WCAG AAA contrast, formal screen-reader testing per route, color-blind palette validation, RTL support, i18n. These are explicitly deferred. If a downstream user / employer requires AA compliance, it's a focused follow-up pass, not a constant gate.
