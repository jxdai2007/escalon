# Changelog

## v0.2.0 — 2026-05-09

Repositions escalon as a standalone Python library + CLI. Web frontend removed.

### Added
- `escalon` CLI entry point with subcommands: `run`, `bench`, `matrix` *(v1.0 stub)*, `export` *(v1.0 stub)*, `serve`.
- Stage-line output formatter (`src/escalon/cli_format.py`) with ANSI auto-stripping when piped.
- Mock pipeline path (`src/escalon/loop/mock_pipeline.py`) reused by both the FastAPI background runner and the CLI default mode — no API keys required for `escalon run`.
- 3 runnable single-file examples: `examples/run_humor.py`, `run_coder.py`, `run_rag.py`.
- New tests: `tests/cli/`, `tests/repo/`, `tests/examples/` covering CLI dispatch, subprocess smoke, repo hygiene, example imports.
- Documentation: `docs/architecture.md`, `docs/strategies.md`, `docs/judges.md`, `docs/benchmarks.md`, `docs/cli.md`.
- `ROADMAP.md` outlining the v1.0 milestones.
- `colorama` runtime dependency.
- `[project.scripts] escalon = "escalon.cli:main"` in `pyproject.toml`.

### Removed
- `escalon-web/` — entire React/Vite/Tailwind/Zustand frontend. Recoverable via the `archive/web-frontend` git branch.
- `escalon-agent/` — unused Node agent prototype. Recoverable via the `archive/escalon-agent` git branch.
- 16 demo PNG screenshots from repo root.
- Stray local artifacts: `.impeccable-live*.json`, `skills-lock*.json`, `agentdb.rvf*`, `escalon.db`, `escalon.sqlite`, `gamma.sqlite`, `ruvector.db`, `.escalon_cache/`.

### Changed
- `.gitignore` extended to keep root clean of databases, caches, demo screenshots, and stray artifacts.

### Deferred to v1.0
- `escalon matrix` (standalone bake-off CLI) — requires BakeoffStorage + Executor wiring beyond v0.2.0 scope. The FastAPI backend path remains available via `escalon serve`.
- `escalon export` (run bundle CLI) — requires persistent run DB.
- MCP stdio server — overpromised in pre-0.2.0 README; deferred to v1.0.
