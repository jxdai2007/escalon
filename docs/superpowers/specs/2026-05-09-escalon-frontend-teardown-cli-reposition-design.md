# Escalon — Frontend Teardown + CLI Reposition (v0.2.0)

**Date:** 2026-05-09
**Authors:** Jollen Dai · Lyric Hagen (hackathon co-founder)
**Status:** Spec — pending implementation plan

---

## 1. Goal

Reposition escalon from a hackathon-flavored web product into a standalone Python library + CLI + research-grade open source repo. Tear down the React frontend. Build a real `escalon` CLI that dispatches to existing pipeline scripts. Rewrite the README to dual-audience (paper-readers + OSS users). Project must read as deep-infra agentic AI work on a 60-second skim, not as a hackathon demo.

## 2. Audience

**Primary:** engineers, researchers, and reviewers landing on the GitHub repo cold. They give it 60–90 seconds before deciding to read more.

**Secondary:** future contributors and Jollen himself for the next 12 months of work on the project.

The repo must stand on its own as a serious open-source artifact. No fellowship language anywhere in the public surface.

## 3. Non-goals (out of scope this pass)

- Building the MCP stdio server (deferred to v1.1; will be added to `ROADMAP.md`).
- Producing real benchmark numbers (placeholders only; gap acknowledged).
- Drafting any application materials (Airtable answers, video, CV).
- Adding new optimization strategies.
- Adding new reference agents.
- Refactoring existing pipeline internals beyond what teardown requires.

## 4. Reality check (current state, 2026-05-09)

| Claim in current README | Reality |
|---|---|
| `escalon` CLI dispatcher (`bench`, `matrix`, `mcp`) | Does not exist. No `cli.py`, no `[project.scripts]`. |
| `escalon-mcp` stdio server with 10 tools | Does not exist. No MCP code in `src/escalon/`. |
| `src/escalon/mcp/` directory | Does not exist. Closest: `src/escalon/integrations/` — also not present. |
| FastAPI backend with SSE | Exists (`src/escalon/api/main.py`). Used by React app. |
| 30+ pytest files | True. |
| Reference agents (humor / coder / rag) | Exist. |
| 5-strategy library | Exists. |
| 3-family judge panel | Exists. |
| `escalon-web/` Vite/React frontend | Exists. To be removed. |

The README oversells in two specific ways (CLI + MCP). This spec corrects both: build the CLI honestly; reframe MCP as roadmap.

## 5. What stays / what goes

### Stays (no changes to internals)
- `src/escalon/` — all Python pipeline code
- `tests/` — all 30+ pytest files
- `data/` — benchmark datasets (humaneval, hotpotqa, humor_nyer)
- `vendor/` — AdaRubrics, sbc-replication
- `papers/`, `refs/` — research references
- `pyproject.toml` — extended with `[project.scripts]` for `escalon` entrypoint
- FastAPI backend (`src/escalon/api/`) — kept for library users who want the HTTP API
- `CLAUDE.md` — kept

### Goes
- `escalon-web/` — entire React/Vite/Tailwind/Zustand frontend. Archived to git branch `archive/web-frontend` before deletion.
- `escalon-agent/` — verify if it's still referenced; remove if dead.
- Demo PNGs in repo root: `bakeoff-after.png`, `home-after.png`, `home-tree-anim.png`, `home-tree-anim2.png`, `loops-current.png`, `loops-final-v2.png`, `loops-fixed.png`, `sim-final.png`, `sim-fix.png`, `sim-fixed-final.png`, `sim-rail-fixed.png`, `v1-trees-form.png`, `sim-final 2.png`, `sim-fix 2.png`, `sim-fixed-final 2.png`, `sim-rail-fixed 2.png`
- Stray `.json` artifacts in root: `.impeccable-live.json`, `.impeccable-live 3.json`, `skills-lock.json`, `skills-lock 2.json`
- Stray binaries/caches in root: `agentdb.rvf`, `agentdb.rvf.lock`, `escalon.db`, `escalon.sqlite`, `gamma.sqlite`, `ruvector.db`, `.escalon_cache/`
- `lahacks26planning/` — out of repo (move to user's local notes; not in public history except via git log)

### Modified
- `README.md` — full rewrite (see §7)
- `pyproject.toml` — add `[project.scripts]` entry: `escalon = "escalon.cli:main"`
- `.gitignore` — add patterns for the cache/db files we just removed so they don't reappear

### New
- `src/escalon/cli.py` — argparse dispatcher. Subcommands wrap existing scripts.
- `docs/architecture.md` — pipeline diagram (mermaid) + module map
- `docs/strategies.md` — 5-strategy table + FORBIDDEN rules + citations
- `docs/judges.md` — 3-family panel + tournament + citations
- `docs/benchmarks.md` — placeholder with TODO markers; will be filled in v1.0
- `docs/cli.md` — full CLI reference
- `examples/run_humor.py` — single-file runnable example
- `examples/run_coder.py` — single-file runnable example
- `examples/run_rag.py` — single-file runnable example
- `CHANGELOG.md` — start at v0.2.0 with the teardown entry
- `ROADMAP.md` — generic "what's next for v1.0" framing; lists MCP server, public benchmark suite, design partner integration as future work (no fellowship language)
- `tests/cli/test_cli_dispatch.py` — TDD tests for the new CLI surface
- `tests/cli/test_cli_smoke.py` — end-to-end subprocess smoke test

## 6. CLI design

Single entrypoint installed via `pip install -e .` or `uv pip install -e .`:

```
escalon --help
escalon --version

escalon run <agent> <task> [--n N] [--out PATH]
    Full optimize loop (introspect → baseline → diagnose → select → execute → winner).
    Streams colored event lines to stdout. Writes run artifact to runs/<id>/.
    Examples:
      escalon run humor humor_nyer --n 5
      escalon run coder humaneval --n 10 --out runs/

escalon bench <agent> <task> [--n N]
    Baseline-only: run agent on eval batch, print scores. No optimize loop.
    Wraps src/escalon/bench/ logic.

escalon matrix <agents> <tasks>
    Cross-model × cross-task matrix. Comma-separated lists.
    Wraps src/escalon/bakeoff/runner.py.

escalon export <run-id> [--out PATH]
    Bundle a completed run as a downloadable zip (spec + lineage + scores).
    Wraps src/escalon/export/ logic.

escalon serve [--port 8000]
    Start FastAPI backend (for library users wanting HTTP API).
    Wraps uvicorn launch of src/escalon/api/main.py.
```

**Output format:** plain stdout, one event per line, color via `colorama` (terminal-detected; piped output strips ANSI). Each line: `[STAGE] message`. Example:

```
[INTROSPECT] archetype=solo  blocks=1  trace_lines=42
[BASELINE]   batch_n=5  μ=0.550  Δ=±0.030
[DIAGNOSE]   block=captioner  blame=0.78  failure_mode=overfit_specificity
[SELECT]     candidates=3  forbidden=2  picked=[prompt-rewrite, self-refine]
[EXECUTE]    variant=prompt-rewrite  μ=0.696  Δ=+0.146  ✓
[EXECUTE]    variant=self-refine     μ=0.621  Δ=+0.071
[WINNER]     prompt-rewrite  μ=0.696  improvement=+26.5%  run_id=r_abc123
```

No screen takeover. No TUI. No mouse. Pipe-friendly. Reads as scientific instrument output.

## 7. README structure (option B — dual-audience)

Section list (each gets a few sentences to a paragraph; total ~600–900 words):

1. **What is escalon** — one-paragraph wedge: architecture-aware meta-optimizer for LLM agents, picks optimization *method class* itself, novelty vs DSPy / TextGrad / OPRO / JudgeFlow.
2. **The pipeline** — 9-step ASCII diagram + 1-line gloss per stage.
3. **Quickstart** — `pip install -e .`, set 3 API keys, `escalon run humor humor_nyer --n 5`, expected output snippet.
4. **The wedge in detail** — meta-selection across optimizer families. Why it matters. Citations to AlphaEvolve, JudgeFlow, DSPy.
5. **Strategy library** — table of 5 strategies + FORBIDDEN rules + which paper each port came from.
6. **Judge panel + rubric** — 3 families (Sonnet 4.5 / Gemini 2.5 / GPT-4.1-mini), tournament ranking, AdaRubric.
7. **Reference agents + datasets** — table of 3 agents (humor / coder / rag) + matching datasets.
8. **Architecture** — link to `docs/architecture.md` with mermaid diagram.
9. **Benchmarks** — link to `docs/benchmarks.md`. Honest placeholder note: "v0.2.0 ships baseline runs only; public benchmark suite is the v1.0 milestone."
10. **Citations** — 6 SOTA papers ported (AdaRubric, JudgeFlow, ArenaRL, Architecture-Aware Eval, JAF, CASTER) with arXiv links.
11. **Roadmap** — link to `ROADMAP.md`.
12. **Authors** — Jollen Dai (`@jxdai2007`) and Lyric Hagen, started as a 2-person LA Hacks 2026 build, continued by Jollen post-hackathon.
13. **License** — MIT (or whatever's already there; verify).

**Hackathon framing rule:** "started as a 2-person LA Hacks 2026 build" appears once, in the Authors section, as biographical truth. Nowhere else. The repo's identity is the project, not its origin event.

**Fellowship language rule:** zero. The word "fellowship" does not appear in any public file (README, ROADMAP, CHANGELOG, docs/).

## 8. Pre-teardown verification gate (TDD)

Before any deletion, write and run a test that the optimize loop completes end-to-end via the new CLI on a tiny batch with stub LLM responses.

**Gate test:** `tests/cli/test_cli_smoke.py::test_run_humor_completes`
- Spawns `escalon run humor humor_nyer --n 2` as subprocess
- Asserts exit code 0
- Asserts stdout contains each stage marker: `[INTROSPECT]`, `[BASELINE]`, `[DIAGNOSE]`, `[SELECT]`, `[EXECUTE]`, `[WINNER]`
- Asserts a run artifact appears under `runs/`
- Uses stubbed/mocked LLM clients (no real API calls in this test) to keep it fast and deterministic

If this test fails before teardown, fix the CLI path first. Do not delete `escalon-web/` until this test is green.

## 9. Test plan (TDD throughout)

The user explicitly asked for TDD with end-to-end coverage and unit tests where needed. Plan:

### 9.1 New tests (write before implementing the code they cover)

**`tests/cli/test_cli_dispatch.py`** — argparse-level unit tests
- `test_help_lists_all_subcommands` — `escalon --help` mentions `run`, `bench`, `matrix`, `export`, `serve`
- `test_version_prints` — `escalon --version` prints semver
- `test_run_requires_agent_and_task` — missing args → exit 2 + usage message
- `test_unknown_subcommand_errors` — unknown verb → exit 2
- `test_run_validates_agent_name` — unknown agent → exit 1 + clear error
- `test_run_validates_task_name` — unknown task → exit 1 + clear error

**`tests/cli/test_cli_smoke.py`** — subprocess end-to-end tests with stubbed LLMs
- `test_run_humor_completes` (the gate test from §8)
- `test_run_coder_completes` — same, for coder agent on humaneval (n=2)
- `test_run_rag_completes` — same, for rag agent on hotpotqa (n=2)
- `test_bench_humor_emits_score` — `escalon bench humor humor_nyer --n 2` exits 0 and prints μ
- `test_export_produces_zip` — given a fixture run, `escalon export <id>` produces a zip with expected manifest
- `test_serve_starts_and_responds` — start `escalon serve` in background, GET `/healthz`, assert 200, kill process

**`tests/cli/test_event_format.py`** — output format unit tests
- `test_stage_lines_have_bracket_prefix` — every emitted line matches `^\[[A-Z]+\]`
- `test_ansi_stripped_when_piped` — output to PIPE has no ANSI escape codes
- `test_ansi_present_when_tty` — output to TTY (mocked) has ANSI codes

**`tests/repo/test_repo_hygiene.py`** — repo-level structural tests
- `test_no_escalon_web_imports` — grep `src/` for `escalon_web` / `escalon-web` → zero hits
- `test_no_demo_pngs_in_root` — root contains no `*.png` files
- `test_pyproject_has_cli_script` — `[project.scripts]` includes `escalon`
- `test_readme_has_no_fellowship_word` — `README.md`, `ROADMAP.md`, `docs/*.md` contain no case-insensitive match for "fellowship" or "lux capital"
- `test_readme_has_no_lahacks_outside_authors` — case-insensitive "LA Hacks" appears only in the Authors section (assert via line-range scan)

**`tests/examples/test_examples_runnable.py`** — examples integration
- `test_run_humor_example_imports` — `examples/run_humor.py` imports without error (smoke import)
- Same for `run_coder.py`, `run_rag.py`

### 9.2 Existing tests
- All 30+ existing pytest files must remain green after teardown.
- If teardown touches a code path covered by an existing test (e.g., loops.py if it had any web-only branch), preserve coverage; do not delete the test, refactor it.

### 9.3 TDD ordering for the implementation plan

The implementation plan that follows this spec must order tasks as: write failing test → minimal code to make it green → refactor → next test. No new functionality enters the repo without a failing test that motivated it.

### 9.4 Coverage target

No hard percentage target. Qualitative gate: every public CLI command and every public README claim has at least one test that would fail if the claim broke.

## 10. Safety + rollback

- Before deleting `escalon-web/`: `git branch archive/web-frontend && git push origin archive/web-frontend` so the entire web app history is recoverable.
- All teardown commits go on a feature branch (`teardown/v0.2.0`), opened as PR against `master`, merged only after all tests green.
- CHANGELOG.md gets a v0.2.0 entry documenting: web frontend removed (recoverable in `archive/web-frontend` branch), CLI added, MCP deferred to v1.1.

## 11. Acceptance criteria

The teardown is "done" when all of these are true:

1. `escalon-web/` is deleted from `master`. Branch `archive/web-frontend` exists with the last working snapshot.
2. `pip install -e .` from a clean clone succeeds.
3. `escalon --help` runs and lists `run`, `bench`, `matrix`, `export`, `serve`.
4. `escalon run humor humor_nyer --n 2` exits 0 and emits all 6 stage markers (with stubbed LLMs in CI; with real LLMs locally).
5. All existing tests green. All new tests green.
6. README has no "fellowship" or "lux capital" references. "LA Hacks 2026" appears only in Authors section.
7. README claims match reality: every CLI command in the README runs; every documented feature is implemented or honestly labeled "roadmap."
8. No demo PNGs, no stray databases, no `.impeccable-live*.json` files in repo root.
9. `docs/architecture.md`, `docs/strategies.md`, `docs/judges.md`, `docs/benchmarks.md`, `docs/cli.md` exist with non-placeholder content (except benchmarks, which is honestly placeholder with TODO markers).
10. `CHANGELOG.md` and `ROADMAP.md` exist.

## 12. Risks + mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Pre-teardown gate test reveals the optimize loop has hidden web-app dependencies | Medium | High — would block teardown | Build CLI dispatcher first as thin wrapper; if it fails, isolate the web coupling and refactor before deleting. Worst case: keep FastAPI as the actual loop runner and have CLI just shell into a localhost POST. |
| API keys missing in CI → smoke tests fail | High | Low | Use stubbed LLM clients in CI tests. Real-LLM tests gated behind `pytest -m smoke` flag. |
| Removing `escalon-web/` breaks deploy / preview URLs that reviewers might already have | Low | Low | The web app is local-dev only per current state; no production deploy. Confirm via grep for vercel.json / netlify.toml / fly.toml. |
| README rewrite drifts off-tone toward marketing prose | Medium | Medium | Keep DESIGN.md §9 voice rules: terse, lowercase body, mono uppercase labels, technical specificity, no exclamation, no emoji. |
| Time pressure (17 days to fellowship deadline) leads to skipping tests | Medium | High | This spec hard-codes TDD. Implementation plan must enforce test-first ordering. |

## 13. Open questions (none blocking)

- License: confirm `LICENSE` file exists; if missing, add MIT.
- `escalon-agent/` directory: alive or dead? Determine during teardown sweep.
- `data/bakeoff.db` referenced in old README: still in use? If yes, keep; if no, gitignore.

These don't block writing the implementation plan. They get answered during execution.

---

**Next step:** invoke writing-plans skill to produce a step-by-step implementation plan from this spec.
