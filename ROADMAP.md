# Roadmap

## v0.2.0 (current)

- Standalone Python lib + `escalon` CLI dispatcher
- `escalon run` (full optimize loop, mock pipeline by default), `bench` (baseline only), `serve` (FastAPI launcher)
- 3 reference agents (humor / coder / rag) on 3 datasets
- 5 optimization strategies + FORBIDDEN rules + meta-selector
- 3-family judge panel + tournament + AdaRubric
- 670+ pytest tests covering pipeline, agents, strategies, eval, CLI
- **Two real measured optimization runs end-to-end:**
  - `coder` + HumanEval n=20 pass@1: 0.850 → 0.950 (+11.8%)
  - `humor` + NewYorker n=20 rubric: 0.559 → 0.609 (+8.9%)
- Real pass@1 scoring path for coder/rag agents (executes test cases, not LLM-rubric proxy)
- Smart-orchestration model swap (glm-5.1 selector, deepseek-v4-pro SBC) — ~$0.50 per n=20 run

## v1.0 (next)

Working toward a research-grade open-source release.

- **Public benchmark suite** — standardized harness, deterministic seeds, leaderboard JSON, comparison vs DSPy / TextGrad / OPRO baselines on shared (agent, task) pairs.
- **MCP stdio server** — first-class MCP integration so escalon can be used as an agent inside Claude Desktop / other MCP hosts. Expose `import_agent`, `run_loop`, `bench`, `select_strategies`, `score_batch`, `diagnose`, etc. as MCP tools.
- **`escalon matrix` CLI** — standalone bake-off without needing the FastAPI server.
- **`escalon export` CLI** — bundle a completed run as a downloadable zip.
- **Strategy library expansion** — add `retrieval-reformulate`, `topology-trim`, `debate`, `model-role-swap`, `tool-restrict`, `mce-context-evolve`.
- **Reproducibility manifest** — model versions, prompt hashes, rubric hashes pinned per run; replay any historical run.
- **Documentation site** — published docs under `docs/`, hosted via GitHub Pages or similar.

## Beyond v1.0

- Self-tuning meta-selector (learn from outcomes across runs).
- Differentiable rubric weights (gradient signal from human rankings).
- Multi-objective optimization (cost x accuracy x latency Pareto fronts).
- Public leaderboard with continuous evaluation against new model releases.
