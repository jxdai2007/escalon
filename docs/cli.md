# CLI reference

Single entrypoint: `escalon`. Installed via `uv pip install -e .` or `pip install -e .`.

## Global flags

| Flag | Meaning |
|---|---|
| `--version` | Print version + exit. |
| `--help` | Print top-level help + exit. |

## `escalon run <agent> <task> [--n N] [--out PATH]`

Run the full optimize loop end-to-end. Streams stage events to stdout.

| Flag | Default | Meaning |
|---|---|---|
| `--n` | 5 | Eval batch size. |
| `--out` | `runs/` | Directory under which to write the run artifact. |

By default uses the **mock pipeline** — no API keys required. Set `ESCALON_USE_MOCK_PIPELINE=0` to use real LLM judges (requires API keys).

Example:

```
$ escalon run humor humor_nyer --n 5
[INTROSPECT] agent=humor archetype=solo blocks=1
[BASELINE]   n=5 mu=0.900 sigma=0.000
[DIAGNOSE]   root_cause=demo
[SELECT]     strategy=prompt-rewrite target=captioner
[EXECUTE]    variant=cli-humor-root+ mu=0.900 delta=+0.000
[WINNER]     agent=cli-humor-root mu=0.900
```

## `escalon bench <agent> <task> [--n N]`

Baseline-only run; no optimize loop. Useful for checking an agent's starting point. Calls real `run_baseline` from the orchestrator (will fail if API keys missing — use `escalon run` for the no-key mock path).

## `escalon matrix <agents> <tasks>` *(v1.0)*

Cross-model x cross-task bake-off. Currently deferred to v1.0; for v0.2.0 use the FastAPI backend (`escalon serve` then POST `/api/bakeoffs`).

## `escalon export <run-id> [--out PATH]` *(v1.0)*

Bundle a completed run into a downloadable zip. Currently deferred to v1.0 — needs persistent run DB.

## `escalon serve [--port 8000] [--host 127.0.0.1]`

Start the FastAPI HTTP backend for library users wanting a programmatic API or to integrate escalon into their own UI.

## Output format

Plain stdout. One event per line. Format: `[STAGE] message`. ANSI color when stdout is a TTY; stripped when piped (so `escalon run ... | grep WINNER` works).

## Environment

| Var | Required | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | Real path only | Claude judge / blocks |
| `GOOGLE_API_KEY` | Real path only | Gemini judge |
| `OPENROUTER_API_KEY` | Real path only | GPT-4.1-mini / DeepSeek third judge |
| `ESCALON_USE_MOCK_PIPELINE` | No | When `1` (default), CLI uses mock pipeline (no API keys). Set to `0` for real LLM path. |
| `ESCALON_RUN_REAL_SMOKE` | No | When set, opt-in real-LLM smoke test runs in pytest. |
