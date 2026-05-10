# Changelog

## v0.2.0 — 2026-05-09

Repositions escalon as a standalone Python library + CLI. Web frontend removed.

### Added
- `escalon` CLI entry point with subcommands: `run`, `bench`, `matrix` *(v1.0 stub)*, `export` *(v1.0 stub)*, `serve`.
- Stage-line output formatter (`src/escalon/cli_format.py`) with ANSI auto-stripping when piped.
- Mock pipeline path (`src/escalon/loop/mock_pipeline.py`) reused by both the FastAPI background runner and the CLI default mode — no API keys required for `escalon run`.
- **Real pass@1 scoring** for coder/rag agents in `src/escalon/loop/real_pipeline.py` — uses `trace.passed` from actual code execution / RAG exact-match instead of LLM-rubric proxy.
- **Two real headline benchmark results** (see `docs/benchmarks.md`):
  - `coder` + HumanEval n=20 pass@1: 0.850 → 0.950 (+11.8%); winner = `prompt-rewrite`
  - `humor` + NewYorker n=20 rubric: 0.559 → 0.609 (+8.9%); winner = `composed:context-compress+critic-insert+self-refine`
- Smart-orchestration model swap in `src/escalon/config.py`: `glm-5.1` for selector + discovery; `deepseek-v4-pro` for SBC + JudgeFlow; `qwen3-coder-30b` for coder agent blocks (weak baseline → real headroom).
- 3 runnable single-file examples: `examples/run_humor.py`, `run_coder.py`, `run_rag.py`.
- New tests: `tests/cli/`, `tests/repo/`, `tests/examples/` covering CLI dispatch, subprocess smoke, repo hygiene, example imports.
- Documentation: `docs/architecture.md`, `docs/strategies.md`, `docs/judges.md`, `docs/benchmarks.md`, `docs/cli.md`, plus per-run writeups under `docs/benchmarks/`.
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
