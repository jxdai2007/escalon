# Strategy library (v0.2.0)

5 optimization strategies ship out of the box. The meta-selector (`src/escalon/introspect/selector.py`) picks 2-3 per (archetype, failure_mode) pair. FORBIDDEN rules veto strategies that are known-bad for a given task class.

| Strategy | What it does | FORBIDDEN when | File | Source paper |
|---|---|---|---|---|
| `prompt-rewrite` | LLM rewrites a block's prompt from collected failure examples. | — | `strategies/prompt_rewrite.py` | DSPy / OPRO lineage |
| `critic-insert` | Adds a critic node downstream of the failing block. | — | `strategies/critic_insert.py` | JudgeFlow |
| `self-consistency` | N=3 samples from the block + aggregation by majority/voting. | No verifiable output signal exists. | `strategies/self_consistency.py` | Wang et al. 2022 |
| `self-refine` | Block critiques and revises its own output in a 2-pass loop. | Math / formally-verifiable correctness tasks (model can't critique its own arithmetic well). | `strategies/self_refine.py` | Madaan et al. 2023 |
| `context-compress` | RECOMP-style summarization of context with `NO_CONTEXT` sentinel. | Multi-hop reasoning (loses needed bridge facts). | `strategies/context_compress.py` | RECOMP |

## FORBIDDEN rules

Source: `src/escalon/introspect/rules.py`. Each rule is a tuple `(strategy, archetype_or_task_class, reason)`. The selector consults these *before* scoring strategies; a vetoed strategy never enters the candidate set.

## v0.2.0 -> v1.0 stretch strategies (not shipped)

`retrieval-reformulate`, `topology-trim`, `debate`, `model-role-swap`, `tool-restrict`, `mce-context-evolve`. See `ROADMAP.md`.
