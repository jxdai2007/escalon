"""Model IDs and tunable knobs. DESIGN §5.3 / §5.2 / §5.4 consolidated."""

from __future__ import annotations

# --- Model routing (ModelSpec strings, see eval/client.py) ---

# Meta-selector — Opus via OpenRouter. DESIGN §5.6.
META_SELECTOR_MODEL = "openrouter/anthropic/claude-opus-4-7"

# Rubric evaluator — Sonnet via OpenRouter. DESIGN §5.2 footnote: Haiku drops r by ~0.11.
RUBRIC_JUDGE_MODEL = "openrouter/anthropic/claude-sonnet-4-5"

# Reference-agent blocks — default Sonnet for multi-agent pipeline. DESIGN §7.2.
AGENT_BLOCK_MODEL = "openrouter/anthropic/claude-sonnet-4-5"

# Summarizer for context-compress strategy (Haiku, cheap). DESIGN App C.
SUMMARIZER_MODEL = "openrouter/anthropic/claude-haiku-4-5"

# Judge panel: 3 diverse families per DESIGN §5.3.
JUDGE_PANEL_MODELS: tuple[str, str, str] = (
    "openrouter/anthropic/claude-sonnet-4-5",  # Anthropic family
    "gemini/gemini-2.5-flash",                  # Google family (direct for cost)
    "openrouter/deepseek/deepseek-chat",        # Third disjoint family
)

# D2 discovery translator — translates findings to StrategyProposals. DESIGN §4.10.
DISCOVERY_TRANSLATOR_MODEL = "openrouter/anthropic/claude-sonnet-4-5"

# SBC failure-mode classifier — needs strong judge. DESIGN §5.5 Layer A.
SBC_CLASSIFIER_MODEL = "openrouter/anthropic/claude-sonnet-4-5"

# JudgeFlow block-blame judge. DESIGN §5.5 Layer B.
JUDGEFLOW_JUDGE_MODEL = "openrouter/anthropic/claude-sonnet-4-5"


# --- AdaRubric knobs (DESIGN §5.2, paper ablations) ---

ADARUBRIC_N = 5                  # criteria levels (1..5)
ADARUBRIC_LAMBDA = 0.5           # recency decay
ADARUBRIC_THETA_J = 2.5          # per-dim filter threshold (DimensionAwareFilter)
ADARUBRIC_DELTA_MIN = 0.5        # pair margin for preference filtering


# --- Tournament knobs (DESIGN §5.4) ---

TOURNAMENT_BATCH_SIZE = 20       # outputs per tournament; 2(N-1) = 38 judge calls


# --- Diagnosis knobs (DESIGN §5.5) ---

JUDGEFLOW_MIN_FAILURES = 3       # need ≥3 failures for stable rank aggregation
JUDGEFLOW_EPSILON_PERCENTILE = 40  # epsilon auto-calibrated to 40th percentile of baseline scores


# --- Eval batch defaults (DESIGN §11) ---

DEFAULT_EVAL_BATCH_SIZE = 20
