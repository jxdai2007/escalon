"""Pydantic request/response models for the escalon HTTP API.

Mirrors DESIGN.md §6 schemas. Referenced also by §5.1 (ArchProfile) and §5.6 (StrategyPick).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Archetype = Literal["solo", "multi-agent", "tool-heavy", "rag-heavy", "hybrid"]


class ArchProfile(BaseModel):
    """Architecture profile produced by the introspector. DESIGN §5.1."""

    archetype: Archetype
    num_blocks: int
    num_tools: int = 0
    max_context_len: int = 0
    uses_memory: bool = False
    uses_retrieval: bool = False
    avg_tokens_per_run: int = 0
    avg_turns: int = 0


class RubricLevel(BaseModel):
    score: int = Field(..., ge=1, le=5)
    label: str
    example: str


class RubricCriterion(BaseModel):
    name: str
    description: str
    weight: float = 1.0
    levels: list[RubricLevel] | None = None
    rationale: str | None = None


class Rubric(BaseModel):
    criteria: list[RubricCriterion]


class FailureMode(BaseModel):
    component: str
    symptom: str
    severity: Literal["low", "medium", "high"]
    evidence: list[str] = Field(default_factory=list)


class BlockBlame(BaseModel):
    block_id: str
    rank_share: float


class CriterionDisagreement(BaseModel):
    """Per-criterion split when council personas disagree."""
    criterion: str
    persona_split: dict[str, float]  # persona_name -> mean score on this criterion
    delta: float                     # max - min across personas


class CouncilDisagreement(BaseModel):
    """Summary of council disagreement on a variant. Spec §Q7."""
    confidence_interval: tuple[float, float]  # 95% CI of overall variant score
    top_disagreements: list[CriterionDisagreement]  # up to 3, sorted by delta desc
    summary: str  # short human-readable summary


class Diagnosis(BaseModel):
    failure_modes: list[FailureMode]
    block_blame: list[BlockBlame]
    root_cause: str
    council_disagreement: CouncilDisagreement | None = None


class StrategyPick(BaseModel):
    """Meta-selector output. DESIGN §5.6."""

    strategy: str
    target: str
    expected_gain: float
    rationale: str
    expected_cost: int = 0


class AtomicMove(BaseModel):
    strategy: str
    target: str
    hyperparams: dict[str, Any] = Field(default_factory=dict)


class ComposedPick(BaseModel):
    plan: list[AtomicMove]
    composition_rationale: str = ""
    expected_gain: float = 0.0


def composed_from_strategy_pick(pick: StrategyPick) -> ComposedPick:
    """Lift a legacy single StrategyPick into a length-1 ComposedPick (back-compat)."""
    return ComposedPick(
        plan=[AtomicMove(
            strategy=pick.strategy,
            target=pick.target,
            hyperparams={},
        )],
        composition_rationale=pick.rationale or "",
        expected_gain=pick.expected_gain,
    )


# ----- Request/response payloads (DESIGN §6) -----


class RegisterAgentRequest(BaseModel):
    code: str | None = None
    spec: dict[str, Any] | None = None
    task_description: str
    example_inputs: list[str]


class RegisterAgentResponse(BaseModel):
    agent_id: str
    archetype: Archetype
    arch_profile: ArchProfile


class BaselineRequest(BaseModel):
    num_samples: int = 20


class BaselineSample(BaseModel):
    input: str
    output: str
    score: float
    trace: list[dict[str, Any]] = Field(default_factory=list)


class BaselineResponse(BaseModel):
    rubric: Rubric
    baseline_score: float
    per_criterion: dict[str, float]
    samples: list[BaselineSample]


class SelectStrategiesResponse(BaseModel):
    picks: list[StrategyPick]
    selector_reasoning: str


class OptimizationWinner(BaseModel):
    strategy: str
    target: str
    final_score: float
    delta: float
    improved_agent_code: str | None = None


class StrategyRunResult(BaseModel):
    strategy: str
    target: str
    final_score: float
    delta: float


class ResultResponse(BaseModel):
    baseline_score: float
    winner: OptimizationWinner | None
    all_runs: list[StrategyRunResult]
    trace_log_url: str | None = None


class PipelineModels(BaseModel):
    """Model identifiers for the three pipeline roles. Defaults match src/escalon/config.py."""

    executor: str = "openrouter/anthropic/claude-sonnet-4-5"
    judge: str = "openrouter/anthropic/claude-sonnet-4-5"
    mutator: str = "openrouter/anthropic/claude-sonnet-4-5"


class AuthorityScore(BaseModel):
    """D2 authority — Spec §4.10."""
    score: float = Field(..., ge=0.0, le=1.0)
    components: dict[str, float] = Field(default_factory=dict)
    components_meta: dict[str, str | int | bool | None] = Field(default_factory=dict)


class DiscoveryFinding(BaseModel):
    """One finding from a D2 search. Spec §4.10."""
    finding_id: str
    query: str
    title: str
    source_url: str
    excerpt: str = ""
    authority: AuthorityScore
    raw_kind: str  # "web" | "paper" | "code"


class StrategyProposal(BaseModel):
    """A D2-translated proposed strategy. Spec §4.10."""
    proposal_id: str
    name: str  # short snake_case
    description: str
    source_urls: list[str]
    authority_score: float
    estimated_effort: Literal["atomic", "composed", "novel-code"]
    pseudocode: str
    status: Literal["pending", "auto_injected", "user_approved", "rejected"] = "pending"
