# Judge panel + tournament

escalon scores agent outputs using a 3-family LLM judge panel and a tournament-style aggregation.

## The 3 families

| Family | Model | Role |
|---|---|---|
| Anthropic | `claude-sonnet-4-5` | Block-level critique + criterion grading |
| Google | `gemini-2.5-flash` | Independent grader (counter-bias to Sonnet) |
| OpenAI / DeepSeek | `gpt-4.1-mini` (via OpenRouter) or `deepseek-chat` | Third grader; tie-breaker |

Why 3 families: single-judge bias is well-documented (PoLL, MT-Bench). 3 families across providers reduce shared training-data biases. Code: `src/escalon/eval/judge_panel.py`.

## Tournament

Each variant is graded by all 3 judges across each rubric criterion. Aggregation: per-criterion mean -> variant total. Ties broken by deeper sample. Code: `src/escalon/eval/tournament.py`.

## Rubric

AdaRubric (vendored at `vendor/AdaRubrics/`) generates task-specific scoring criteria from the task description. Each criterion is binary or 0-1 scaled. Default rubric bakes in `token_efficiency` and `turn_efficiency` for cost-aware scoring. Code: `src/escalon/eval/rubric.py`.

## Personas

The judge panel can wear different personas (strict / generous / domain-expert) loaded from `src/escalon/eval/personas.yaml`. Personas reduce single-axis grader bias.

## Citations

- PoLL: Verga et al., *Replacing Judges with Juries* (2024)
- MT-Bench: Zheng et al. (2023)
- AdaRubric: vendored, see `vendor/AdaRubrics/README.md`
- SBC replication: `vendor/sbc-replication/` — 3,076 labeled traces used for judge calibration
