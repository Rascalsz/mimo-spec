"""Tests for the config module."""

from __future__ import annotations

import os

import pytest

from mimo_spec.config import ReasoningDepth, Settings


def test_default_settings() -> None:
    s = Settings(api_key="test-key")
    assert s.base_url == "https://api.xiaomimimo.com/v1"
    assert s.model == "MiMo-V2.5-Pro"
    assert s.max_concurrency == 4


def test_reasoning_depth_enum() -> None:
    assert ReasoningDepth("shallow") == ReasoningDepth.SHALLOW
    assert ReasoningDepth("balanced") == ReasoningDepth.BALANCED
    assert ReasoningDepth("deep") == ReasoningDepth.DEEP


def test_validate_raises_without_key() -> None:
    s = Settings(api_key="")
    with pytest.raises(EnvironmentError, match="MIMO_API_KEY"):
        s.validate()


def test_validate_passes_with_key() -> None:
    s = Settings(api_key="sk-test")
    s.validate()  # Should not raise
