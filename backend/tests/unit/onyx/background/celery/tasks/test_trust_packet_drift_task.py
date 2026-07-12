from __future__ import annotations

from contextlib import contextmanager
from typing import Any
from unittest import mock
from unittest.mock import MagicMock

from onyx.background.celery.tasks.trust_packet_generation import drift as drift_task
from onyx.skills.trust_packet.drift_detection import DriftCheckSummary


def _summary() -> DriftCheckSummary:
    return DriftCheckSummary(
        tenant_id="t1",
        skills_considered=1,
        skills_checked=1,
        evidence_refs_scanned=3,
        drift_candidates_created=1,
        suppressed=0,
        errors=0,
        deadline_exceeded=False,
    )


def _patch_session(monkeypatch: Any) -> MagicMock:
    fake_session = MagicMock(name="db_session")

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield fake_session

    monkeypatch.setattr(drift_task, "get_session_with_current_tenant", fake_ctx)
    return fake_session


def test_drift_task_runs_orchestration_under_tenant(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> DriftCheckSummary:
        captured.update(kwargs)
        return _summary()

    monkeypatch.setattr(drift_task, "run_drift_check_for_tenant", fake_run)
    monkeypatch.setattr(
        drift_task, "get_detection_actor_user", lambda _db_session: mock.MagicMock()
    )
    monkeypatch.setattr(
        drift_task,
        "IndexedSlackSkillDiscoveryService",
        lambda: mock.MagicMock(name="discovery_service"),
    )
    _patch_session(monkeypatch)

    drift_task.run_trust_packet_drift.run(tenant_id="t1")

    assert captured["tenant_id"] == "t1"
    assert captured["threshold"] == 0.7
    assert callable(captured["redetect_fn"])
    assert "max_skills" in captured
    assert "min_interval" in captured


def test_drift_task_skips_when_no_actor(monkeypatch: Any) -> None:
    ran = {"called": False}

    def fake_run(**_kwargs: Any) -> DriftCheckSummary:
        ran["called"] = True
        return _summary()

    monkeypatch.setattr(drift_task, "run_drift_check_for_tenant", fake_run)
    monkeypatch.setattr(
        drift_task, "get_detection_actor_user", lambda _db_session: None
    )
    monkeypatch.setattr(
        drift_task,
        "IndexedSlackSkillDiscoveryService",
        lambda: mock.MagicMock(name="discovery_service"),
    )
    _patch_session(monkeypatch)

    drift_task.run_trust_packet_drift.run(tenant_id="t1")
    assert ran["called"] is False


def test_drift_task_swallows_exceptions(monkeypatch: Any) -> None:
    def _boom(**_kwargs: Any) -> DriftCheckSummary:
        raise RuntimeError("db down")

    monkeypatch.setattr(drift_task, "run_drift_check_for_tenant", _boom)
    monkeypatch.setattr(
        drift_task, "get_detection_actor_user", lambda _db_session: mock.MagicMock()
    )
    monkeypatch.setattr(
        drift_task,
        "IndexedSlackSkillDiscoveryService",
        lambda: mock.MagicMock(name="discovery_service"),
    )
    _patch_session(monkeypatch)

    # Must not raise — a failed tenant cycle should not crash the worker.
    drift_task.run_trust_packet_drift.run(tenant_id="t1")
