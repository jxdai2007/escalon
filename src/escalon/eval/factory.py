from __future__ import annotations

from escalon.eval.base import Evaluator, StackedEvaluator
from escalon.eval.rubric import RubricEvaluator


def build_evaluator(spec, *, models: dict[str, str]) -> Evaluator:
    if spec is None:
        spec = "council"  # Phase 3c: default switched from 'rubric' to 'council'
    if isinstance(spec, str):
        return _build_named(spec, models=models)
    if isinstance(spec, dict):
        if spec.get("name") == "stacked":
            members = [
                (build_evaluator(m_spec, models=models), float(weight))
                for m_spec, weight in spec.get("members", [])
            ]
            return StackedEvaluator(members)
        return _build_named(spec.get("name"), models=models, **spec.get("config", {}))
    raise ValueError(f"unknown evaluator spec: {spec!r}")


def _build_named(name: str, *, models: dict[str, str], **kwargs) -> Evaluator:
    if name == "rubric":
        return RubricEvaluator(judge_model=models["judge"])
    if name == "council":
        # Lazy import — CouncilEvaluator added by T14
        from escalon.eval.council import CouncilEvaluator, CouncilConfig
        config = CouncilConfig(**kwargs) if kwargs else CouncilConfig()
        return CouncilEvaluator(config=config)
    raise ValueError(f"unknown evaluator name: {name!r}")
