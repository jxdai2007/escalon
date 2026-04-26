"""LineageTree — strict top-down accepted-spine tree. Spec §2."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field, PrivateAttr

from ..agents.base import Trace
from .canonical import canonical_form
from .config import AgentVersion


class LineageNode(BaseModel):
    id: str
    parent_id: str | None = None
    version: AgentVersion
    score: float
    delta_from_parent: float = 0.0
    strategy: str = ""
    target: str = ""
    rationale: str = ""
    source: str = "root"
    failure_reason: str | None = None
    accepted: bool = False
    layer: int = 0
    diff_from_parent: dict = Field(default_factory=dict)
    per_criterion_scores: dict = Field(default_factory=dict)
    eval_metadata: dict = Field(default_factory=dict)
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # Metric atoms — persisted to lineage_nodes table (Task 6)
    tokens_in_total: int | None = None
    tokens_out_total: int | None = None
    reasoning_tokens_total: int | None = None
    cost_usd: float | None = None
    latency_ms_p50: int | None = None
    latency_ms_p95: int | None = None
    turns_avg: float | None = None
    tool_turns_avg: float | None = None
    n_samples: int | None = None
    score_ci_low: float | None = None
    score_ci_high: float | None = None
    score_std: float | None = None
    # Ephemeral — excluded from JSON serialisation (Task 7)
    _traces: list = PrivateAttr(default_factory=list)
    _per_sample_scores: list = PrivateAttr(default_factory=list)

    model_config = {"arbitrary_types_allowed": True}


class LineageTree(BaseModel):
    loop_id: str
    root_id: str
    current_best_id: str
    nodes: dict[str, LineageNode] = Field(default_factory=dict)
    accepted_spine: list[str] = Field(default_factory=list)

    _traces: dict[str, list[Trace]] = PrivateAttr(default_factory=dict)
    _canonicals: set[str] = PrivateAttr(default_factory=set)

    model_config = {"arbitrary_types_allowed": True}

    @classmethod
    def from_root(cls, root: AgentVersion, loop_id: str) -> LineageTree:
        node = LineageNode(
            id=root.id,
            parent_id=None,
            version=root,
            score=root.score,
            delta_from_parent=0.0,
            accepted=True,
            layer=0,
            source="root",
        )
        tree = cls(
            loop_id=loop_id,
            root_id=root.id,
            current_best_id=root.id,
            nodes={root.id: node},
            accepted_spine=[root.id],
        )
        tree._canonicals.add(canonical_form(root.spec))
        return tree

    def add(
        self,
        *,
        variant: AgentVersion,
        parent: LineageNode,
        score: float,
        traces: list[Trace],
        pick_strategy: str,
        pick_target: str,
        rationale: str,
        source: str,
        delta: float,
        diff: dict | None = None,
        per_criterion: dict | None = None,
        eval_metadata: dict | None = None,
        # Per-variant LLM telemetry (Sierra)
        tokens_in_total: int | None = None,
        tokens_out_total: int | None = None,
        reasoning_tokens_total: int | None = None,
        cost_usd: float | None = None,
        latency_ms_p50: int | None = None,
        latency_ms_p95: int | None = None,
    ) -> LineageNode:
        node = LineageNode(
            id=variant.id,
            parent_id=parent.id,
            version=variant,
            score=score,
            delta_from_parent=delta,
            strategy=pick_strategy,
            target=pick_target,
            rationale=rationale,
            source=source,
            accepted=False,
            layer=parent.layer,  # rejected stays on parent's layer
            diff_from_parent=diff or {},
            per_criterion_scores=per_criterion or {},
            eval_metadata=eval_metadata or {},
            tokens_in_total=tokens_in_total,
            tokens_out_total=tokens_out_total,
            reasoning_tokens_total=reasoning_tokens_total,
            cost_usd=cost_usd,
            latency_ms_p50=latency_ms_p50,
            latency_ms_p95=latency_ms_p95,
        )
        self.nodes[variant.id] = node
        self._traces[variant.id] = list(traces)
        self._canonicals.add(canonical_form(variant.spec))
        return node

    def advance_spine(self, node_id: str) -> None:
        node = self.nodes[node_id]
        node.accepted = True
        parent = self.nodes[node.parent_id] if node.parent_id else None
        node.layer = (parent.layer + 1) if parent else 0
        self.accepted_spine.append(node_id)
        self.current_best_id = node_id

    def failures_for(self, parent: LineageNode) -> list[LineageNode]:
        return [n for n in self.nodes.values() if n.parent_id == parent.id and not n.accepted]

    def traces_of(self, agent: AgentVersion) -> list[Trace]:
        return list(self._traces.get(agent.id, []))

    def attach_traces(self, node_id: str, traces: list[Trace]) -> None:
        self._traces[node_id] = list(traces)

    def worst_traces_of(self, agent: AgentVersion | LineageNode, k: int = 5) -> list[Trace]:
        node_id = agent.id
        traces = self._traces.get(node_id, [])
        rated = [(t.score if t.score is not None else 0.0, t) for t in traces]
        rated.sort(key=lambda x: x[0])
        return [t for _, t in rated[:k]]

    def has_canonical(self, variant: AgentVersion) -> bool:
        return canonical_form(variant.spec) in self._canonicals
