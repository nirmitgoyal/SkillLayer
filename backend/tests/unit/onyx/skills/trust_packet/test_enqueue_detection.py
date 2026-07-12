"""Unit tests for enqueue_trust_packet_detection kwargs behaviour.

Verifies that the optional ``reasoning_effort`` argument is included in the
Celery send_task kwargs only when it is not None. The ``model_name`` override
has been removed (detection is pinned to Claude Haiku 4.5 on Bedrock).
"""

from __future__ import annotations

from unittest.mock import MagicMock

from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_detection,
)


def _make_app() -> MagicMock:
    app = MagicMock()
    app.send_task = MagicMock()
    return app


def test_enqueue_detection_without_overrides_omits_optional_kwargs() -> None:
    app = _make_app()

    enqueue_trust_packet_detection(app, tenant_id="tenant-1")

    _, call_kwargs = app.send_task.call_args
    sent_kwargs: dict = call_kwargs["kwargs"]

    assert "model_name" not in sent_kwargs
    assert "reasoning_effort" not in sent_kwargs
    assert sent_kwargs["tenant_id"] == "tenant-1"
    assert sent_kwargs["mode"] == "incremental"


def test_enqueue_detection_with_only_reasoning_effort_includes_effort_only() -> None:
    app = _make_app()

    enqueue_trust_packet_detection(
        app,
        tenant_id="tenant-4",
        reasoning_effort="low",
    )

    _, call_kwargs = app.send_task.call_args
    sent_kwargs: dict = call_kwargs["kwargs"]

    assert sent_kwargs["reasoning_effort"] == "low"
    assert "model_name" not in sent_kwargs


def test_enqueue_detection_includes_business_types_only_when_non_empty() -> None:
    app = _make_app()
    enqueue_trust_packet_detection(
        app, tenant_id="tenant-5", business_types=["ecommerce"]
    )
    _, call_kwargs = app.send_task.call_args
    assert call_kwargs["kwargs"]["business_types"] == ["ecommerce"]

    app = _make_app()
    enqueue_trust_packet_detection(app, tenant_id="tenant-6", business_types=[])
    _, call_kwargs = app.send_task.call_args
    # Empty list is the legacy path — omitted from the task kwargs entirely.
    assert "business_types" not in call_kwargs["kwargs"]
