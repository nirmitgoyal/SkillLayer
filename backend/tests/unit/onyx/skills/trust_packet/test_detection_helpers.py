"""Unit tests for detection helper functions.

Covers ``_resolve_reasoning_effort`` in
``onyx.background.celery.tasks.trust_packet_generation.detection``.

``_resolve_detection_llm`` is now pinned to Claude Haiku 4.5 on Bedrock and is
covered by
``backend/tests/unit/onyx/background/celery/tasks/trust_packet_generation/test_detection_model.py``.
"""

from __future__ import annotations

import pytest

from onyx.background.celery.tasks.trust_packet_generation.detection import (
    _resolve_reasoning_effort,
)
from onyx.llm.models import ReasoningEffort

# ---------------------------------------------------------------------------
# _resolve_reasoning_effort
# ---------------------------------------------------------------------------


def test_resolve_reasoning_effort_none_returns_medium() -> None:
    assert _resolve_reasoning_effort(None) is ReasoningEffort.MEDIUM


def test_resolve_reasoning_effort_valid_low() -> None:
    assert _resolve_reasoning_effort("low") is ReasoningEffort.LOW


def test_resolve_reasoning_effort_valid_medium() -> None:
    assert _resolve_reasoning_effort("medium") is ReasoningEffort.MEDIUM


def test_resolve_reasoning_effort_valid_high() -> None:
    assert _resolve_reasoning_effort("high") is ReasoningEffort.HIGH


def test_resolve_reasoning_effort_unrecognized_logs_warning_and_returns_medium(
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = _resolve_reasoning_effort("ultra")

    assert result is ReasoningEffort.MEDIUM
    assert "ultra" in caplog.text
