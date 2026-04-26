"""Tests for PipelineModels config block and LoopConfig.models field."""

import pytest
from escalon.api.models import PipelineModels
from escalon.loop.config import LoopConfig


def test_pipeline_models_default_values_present():
    pm = PipelineModels()
    assert pm.executor
    assert pm.judge
    assert pm.mutator


def test_loop_config_accepts_pipeline_models():
    cfg = LoopConfig.model_construct(
        models=PipelineModels(
            executor="openai/gpt-4o-mini",
            judge="anthropic/claude-haiku",
            mutator="anthropic/claude-sonnet-4.5",
        ),
    )
    assert cfg.models.executor == "openai/gpt-4o-mini"


def test_loop_config_models_default_when_omitted():
    cfg = LoopConfig.model_construct()
    # Default factory must produce a valid PipelineModels with non-empty strings
    assert cfg.models is not None
    assert cfg.models.executor
