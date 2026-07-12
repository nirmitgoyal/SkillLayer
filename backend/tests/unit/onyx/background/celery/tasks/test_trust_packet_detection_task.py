from __future__ import annotations

from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from onyx.background.celery.tasks.trust_packet_generation import detection
from onyx.skills.trust_packet.catalog import BusinessType


@pytest.fixture(autouse=True)
def _stored_business_types(monkeypatch: Any) -> None:
    """The beat path (no explicit business_types) now resolves the vertical(s)
    from the per-tenant store (T6/T12). Default to a selected vertical so the
    existing "detection runs" tests exercise the sweep; the skip test overrides
    this to an empty selection."""
    monkeypatch.setattr(
        detection, "get_business_types", lambda: (BusinessType.ECOMMERCE,)
    )


@pytest.fixture(autouse=True)
def _stub_detection_llm(monkeypatch: Any) -> None:
    """The task resolves a Bedrock (DB-backed) LLM before running the sweep.
    Unit tests never init the SQL engine, so stub the resolver to a fake LLM."""
    monkeypatch.setattr(
        detection, "_resolve_detection_llm", lambda: MagicMock(name="detection_llm")
    )


def test_task_runs_orchestrator_within_tenant_session(monkeypatch: Any) -> None:
    fake_session = MagicMock(name="db_session")

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield fake_session

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)

    captured: dict[str, Any] = {}

    def fake_run(*, db_session: Any, tenant_id: str, **_kw: Any) -> Any:
        captured["db_session"] = db_session
        captured["tenant_id"] = tenant_id
        return detection.ScheduledDetectionSummary(
            tenant_id=tenant_id,
            actor_email="admin@acme.example",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        )

    monkeypatch.setattr(detection, "run_scheduled_detection_for_tenant", fake_run)
    monkeypatch.setattr(
        detection, "run_auto_pr_cycle_for_tenant", lambda **_kw: _noop_cycle()
    )

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert captured["db_session"] is fake_session
    assert captured["tenant_id"] == "public"


def test_task_swallows_exceptions(monkeypatch: Any) -> None:
    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)

    def boom(**_kwargs: Any) -> Any:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(detection, "run_scheduled_detection_for_tenant", boom)

    # Must not raise — a failed tenant cycle should not crash the worker.
    detection.run_trust_packet_detection.run(tenant_id="public")


def test_task_runs_auto_pr_cycle_after_detection(monkeypatch: Any) -> None:
    fake_session = MagicMock(name="db_session")

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield fake_session

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)
    monkeypatch.setattr(
        detection,
        "run_scheduled_detection_for_tenant",
        lambda **_kw: detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email="a@b.c",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        ),
    )

    captured: dict[str, Any] = {}

    def fake_cycle(**kwargs: Any) -> Any:
        captured.update(kwargs)
        from onyx.skills.trust_packet.auto_pr import AutoPrCycleSummary

        return AutoPrCycleSummary(
            tenant_id="public",
            actor_email="a@b.c",
            detected_considered=1,
            advanced=1,
            reconciled=0,
            opened=0,
            failed=0,
            errors=0,
        )

    monkeypatch.setattr(detection, "run_auto_pr_cycle_for_tenant", fake_cycle)

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert captured["tenant_id"] == "public"
    assert "discovery_service" in captured
    assert "enqueue_generation" in captured
    # Enqueue callable bridges to the generation task with the resolved tenant.
    assert callable(captured["enqueue_generation"])


def test_task_auto_pr_failure_does_not_crash_worker(monkeypatch: Any) -> None:
    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)
    monkeypatch.setattr(
        detection,
        "run_scheduled_detection_for_tenant",
        lambda **_kw: detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email=None,
            channels_total=0,
            channels_considered=0,
            channels_processed=0,
            candidates_written=0,
            deadline_exceeded=False,
        ),
    )

    def boom(**_kw: Any) -> Any:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(detection, "run_auto_pr_cycle_for_tenant", boom)
    # Must not raise.
    detection.run_trust_packet_detection.run(tenant_id="public")


def test_beat_path_skips_detection_when_business_type_unset(monkeypatch: Any) -> None:
    # T12: no vertical selected -> the detection sweep is skipped entirely (no
    # legacy open-ended mining). The auto-PR reconcile still runs.
    monkeypatch.setattr(detection, "get_business_types", lambda: ())

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)

    detection_calls: list[dict[str, Any]] = []

    def fake_run(**kwargs: Any) -> Any:
        detection_calls.append(kwargs)
        raise AssertionError("detection sweep must not run when vertical unset")

    monkeypatch.setattr(detection, "run_scheduled_detection_for_tenant", fake_run)

    auto_pr_calls: list[dict[str, Any]] = []

    def fake_cycle(**kwargs: Any) -> Any:
        auto_pr_calls.append(kwargs)
        from onyx.skills.trust_packet.auto_pr import AutoPrCycleSummary

        return AutoPrCycleSummary(
            tenant_id="public",
            actor_email=None,
            detected_considered=0,
            advanced=0,
            reconciled=0,
            opened=0,
            failed=0,
            errors=0,
        )

    monkeypatch.setattr(detection, "run_auto_pr_cycle_for_tenant", fake_cycle)

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert detection_calls == []
    assert len(auto_pr_calls) == 1


def test_explicit_business_types_drive_catalog_fill(monkeypatch: Any) -> None:
    # An explicit per-run override (manual route) is passed straight through to
    # the detection sweep even when the store is empty.
    monkeypatch.setattr(detection, "get_business_types", lambda: ())

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)

    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email="a@b.c",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        )

    monkeypatch.setattr(detection, "run_scheduled_detection_for_tenant", fake_run)
    monkeypatch.setattr(
        detection, "run_auto_pr_cycle_for_tenant", lambda **_kw: _noop_cycle()
    )

    detection.run_trust_packet_detection.run(
        tenant_id="public", business_types=["ecommerce"]
    )

    assert captured["business_types"] == (BusinessType.ECOMMERCE,)


def test_demo_force_refund_scopes_auto_pr_bypass_to_refund_slug(
    monkeypatch: Any,
) -> None:
    # DEMO ONLY: the flag bypasses the auto-PR evidence-strength gate for the
    # refund slug ONLY (via force_advance_slugs) — NOT a blanket threshold drop.
    # The normal threshold is still passed so every other slug stays gated.
    monkeypatch.setattr(detection, "TRUST_PACKET_DEMO_FORCE_REFUND", True)

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)
    monkeypatch.setattr(
        detection,
        "run_scheduled_detection_for_tenant",
        lambda **_kw: detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email="a@b.c",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        ),
    )

    captured: dict[str, Any] = {}

    def fake_cycle(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return _noop_cycle()

    monkeypatch.setattr(detection, "run_auto_pr_cycle_for_tenant", fake_cycle)

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert captured["force_advance_slugs"] == frozenset({"refund_eligibility"})
    # Gate is NOT globally removed: normal threshold still applies to other slugs.
    assert (
        captured["threshold"]
        == detection.TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD
    )


def test_auto_pr_gate_unchanged_when_demo_off(monkeypatch: Any) -> None:
    # Flag off (default): normal threshold, no forced slugs — strict no-op.
    monkeypatch.setattr(detection, "TRUST_PACKET_DEMO_FORCE_REFUND", False)

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)
    monkeypatch.setattr(
        detection,
        "run_scheduled_detection_for_tenant",
        lambda **_kw: detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email="a@b.c",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        ),
    )

    captured: dict[str, Any] = {}

    def fake_cycle(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return _noop_cycle()

    monkeypatch.setattr(detection, "run_auto_pr_cycle_for_tenant", fake_cycle)

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert captured["force_advance_slugs"] == frozenset()
    assert (
        captured["threshold"]
        == detection.TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD
    )


def test_demo_force_refund_defaults_vertical_when_store_empty(
    monkeypatch: Any,
) -> None:
    # T12 normally skips the sweep when no vertical is stored. DEMO mode forces
    # ecommerce so the sweep (and the *refund* relabel inside it) still runs for
    # any tenant.
    monkeypatch.setattr(detection, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    monkeypatch.setattr(detection, "get_business_types", lambda: ())

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield MagicMock()

    monkeypatch.setattr(detection, "get_session_with_current_tenant", fake_ctx)

    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return detection.ScheduledDetectionSummary(
            tenant_id="public",
            actor_email="a@b.c",
            channels_total=1,
            channels_considered=1,
            channels_processed=1,
            candidates_written=1,
            deadline_exceeded=False,
        )

    monkeypatch.setattr(detection, "run_scheduled_detection_for_tenant", fake_run)
    monkeypatch.setattr(
        detection, "run_auto_pr_cycle_for_tenant", lambda **_kw: _noop_cycle()
    )

    detection.run_trust_packet_detection.run(tenant_id="public")

    assert captured["business_types"] == (BusinessType.ECOMMERCE,)


def _noop_cycle() -> Any:
    from onyx.skills.trust_packet.auto_pr import AutoPrCycleSummary

    return AutoPrCycleSummary(
        tenant_id="public",
        actor_email=None,
        detected_considered=0,
        advanced=0,
        reconciled=0,
        opened=0,
        failed=0,
        errors=0,
    )
