"""Model IDs and tunable knobs. DESIGN §5.3 / §5.2 / §5.4 consolidated."""

from __future__ import annotations

# --- Model routing (ModelSpec strings, see eval/client.py) ---
# v0.2.0 cost-cut swap (2026-05-09): swapped Opus/Sonnet → DeepSeek-v4 / Qwen3-coder /
# Haiku-4.5 / GLM-4.7 across the panel. ~10-20× cheaper for benchmark runs while
# keeping 3-family judge diversity (Anthropic + Google + Z-AI/Zhipu).

# Meta-selector — DeepSeek v4 Pro reasoning. Called once per loop. Was Opus.
META_SELECTOR_MODEL = "openrouter/deepseek/deepseek-v4-pro"

# Rubric evaluator — DeepSeek v3.2 (cheap, strong scoring). Was Sonnet 4.5.
RUBRIC_JUDGE_MODEL = "openrouter/deepseek/deepseek-v3.2"

# Reference-agent blocks — Qwen3-coder-plus (code-specialized, biggest cost saver).
# Was Sonnet 4.5.
AGENT_BLOCK_MODEL = "openrouter/qwen/qwen3-coder-plus"

# Summarizer for context-compress strategy (Haiku, cheap). DESIGN App C.
# Note: real OR ID uses dot, was hyphen.
SUMMARIZER_MODEL = "openrouter/anthropic/claude-haiku-4.5"

# Judge panel: 3 diverse families per DESIGN §5.3.
JUDGE_PANEL_MODELS: tuple[str, str, str] = (
    "openrouter/anthropic/claude-haiku-4.5",   # Anthropic family (was sonnet-4-5)
    "gemini/gemini-2.5-flash",                  # Google family (direct for cost) — kept
    "openrouter/z-ai/glm-4.7",                  # Z-AI family (was deepseek-chat)
)

# D2 discovery translator — translates findings to StrategyProposals. DESIGN §4.10.
DISCOVERY_TRANSLATOR_MODEL = "openrouter/deepseek/deepseek-v3.2"

# SBC failure-mode classifier — Haiku 4.5 (classification, cheap). DESIGN §5.5 Layer A.
SBC_CLASSIFIER_MODEL = "openrouter/anthropic/claude-haiku-4.5"

# JudgeFlow block-blame judge. DESIGN §5.5 Layer B.
JUDGEFLOW_JUDGE_MODEL = "openrouter/anthropic/claude-haiku-4.5"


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
