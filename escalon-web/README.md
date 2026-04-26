# escalon-web

Production React + TypeScript + Vite port of the prototype in `app/`.

## Run

```
cd escalon-web
npm install
npm run dev          # http://localhost:5173
npm run build        # tsc --noEmit && vite build
```

The frontend expects the escalon backend at `/api/*` and `/api/loops/:id/events` (SSE).
Configure the dev proxy in `vite.config.ts` if the backend is on a non-default host.

## Layout

```
src/
  App.tsx                      # routes (react-router v6)
  main.tsx                     # bootstrap
  design-system/cognition.css  # design tokens + component CSS (concatenated verbatim)
  lib/
    types.ts                   # backend shapes
    api.ts                     # fetch client
    sse.ts                     # useLoopEvents
    escalon-data.ts              # static catalog (strategies, rubrics, reference agents)
    sim-engine.ts              # 9-step pipeline generator
    useSimulation.ts           # hook wrapping sim-engine
    lineage-layout.ts          # node tree layout
  components/                  # AppHeader, Sidebar, Toast, primitives (CubeC, StatusDot, …)
  store/useUIStore.ts          # toast queue + recent-loop ids (zustand)
  routes/
    LoopList.tsx               # ✓ wired to /api/loops
    LoopViewer.tsx             # ✓ SSE-driven
    NewLoop.tsx                # ✓ 3-step wizard, posts /api/loops
    RunSim.tsx                 # ✓ client-side pipeline simulator
    Agents.tsx Strategies.tsx Rubrics.tsx Runs.tsx
```

## Notes on the port

- The simulator is **fully client-side** — the 9 pipeline steps, judge votes, variant
  iteration and tournament all run inside `sim-engine.ts` so the demo works without a
  backend. SSE wiring (`useLoopEvents`) is reserved for real loop runs.
- `escalon-data.ts` is the same hardcoded catalog used by the prototype; backend
  archetype-detection / forbidden-rules logic is mirrored client-side for the demo
  selector path.
- Design tokens live entirely in `cognition.css` — no CSS-in-JS. All component classes
  used by the JSX prototype are preserved 1:1.
