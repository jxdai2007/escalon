# gamma-web

Frontend dashboard for gamma autoresearch platform. Vite + React + TypeScript + Tailwind v4.

## Setup

```bash
cd gamma-web
npm install
```

## Development

Run backend first (from repo root):

```bash
cd .. && uv run uvicorn gamma.api.main:app --reload --port 8000
```

Then run frontend:

```bash
npm run dev
```

- Backend: http://localhost:8000
- Frontend: http://localhost:5173 (proxies /api → backend)

## Routes

- `/` — loop list
- `/new` — 3-step wizard
- `/loops/:loop_id` — live loop viewer

## Key files

- `src/lib/types.ts` — TypeScript types mirroring backend pydantic models
- `src/lib/api.ts` — REST client
- `src/lib/sse.ts` — SSE subscription helper
- `src/store/useLoopStore.ts` — zustand global state
- `src/design-system/tokens.css` — color/type/spacing CSS vars

## Build

```bash
npm run build    # outputs dist/
npm run preview  # serves dist/ locally
```

## For Claude Design

See `../docs/superpowers/specs/design-system.md` for aesthetic anchors + anti-patterns. Each component in `src/components/` has a `TODO(claude-design)` comment with the exact visual spec.

Prop interfaces are locked — do not change them without updating `src/lib/types.ts` and corresponding callers.
