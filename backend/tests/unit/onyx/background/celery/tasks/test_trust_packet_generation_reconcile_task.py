from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

from onyx.background.celery.tasks.trust_packet_generation import (
    reconcile as reconcile_task,
)


def _patch_session(monkeypatch: Any) -> MagicMock:
    fake_session = MagicMock(name="db_session")

    @contextmanager
    def fake_ctx():  # type: ignore[no-untyped-def]
        yield fake_session

    monkeypatch.setattr(reconcile_task, "get_session_with_current_tenant", fake_ctx)
    return fake_session


def _run(run_id: str) -> SimpleNamespace:
    return SimpleNamespace(id=UUID(run_id))


def test_reconcile_re_enqueues_each_stale_run(monkeypatch: Any) -> None:
    _patch_session(monkeypatch)
    stale = [
        _run("00000000-0000-0000-0000-000000000001"),
        _run("00000000-0000-0000-0000-000000000002"),
    ]
    captured: dict[str, Any] = {}

    def fake_list(_db_session: Any, *, older_than: Any) -> list[SimpleNamespace]:
        captured["older_than"] = older_than
        return stale

    monkeypatch.setattr(reconcile_task, "list_stale_queued_generation_runs", fake_list)

    calls: list[dict[str, Any]] = []

    def fake_enqueue(*, run_id: Any, tenant_id: str, **_: Any) -> None:
        calls.append({"run_id": run_id, "tenant_id": tenant_id})

    monkeypatch.setattr(reconcile_task, "enqueue_trust_packet_generation", fake_enqueue)

    reconcile_task.run_trust_packet_generation_reconcile.run(tenant_id="t1")

    assert [c["run_id"] for c in calls] == [r.id for r in stale]
    assert all(c["tenant_id"] == "t1" for c in calls)
    # cutoff is now - min_age, so it must be in the past (not None / not now).
    assert captured["older_than"] is not None


def test_reconcile_no_stale_runs_enqueues_nothing(monkeypatch: Any) -> None:
    _patch_session(monkeypatch)
    monkeypatch.setattr(
        reconcile_task,
        "list_stale_queued_generation_runs",
        lambda _db, **_kw: [],
    )
    called = {"n": 0}

    def fake_enqueue(**_kwargs: Any) -> None:
        called["n"] += 1

    monkeypatch.setattr(reconcile_task, "enqueue_trust_packet_generation", fake_enqueue)

    reconcile_task.run_trust_packet_generation_reconcile.run(tenant_id="t1")
    assert called["n"] == 0


def test_reconcile_isolates_per_run_enqueue_failure(monkeypatch: Any) -> None:
    _patch_session(monkeypatch)
    stale = [
        _run("00000000-0000-0000-0000-000000000001"),
        _run("00000000-0000-0000-0000-000000000002"),
    ]
    monkeypatch.setattr(
        reconcile_task,
        "list_stale_queued_generation_runs",
        lambda _db, **_kw: stale,
    )
    ok: list[Any] = []

    def fake_enqueue(*, run_id: Any, **_: Any) -> None:
        if run_id == stale[0].id:
            raise RuntimeError("broker blip")
        ok.append(run_id)

    monkeypatch.setattr(reconcile_task, "enqueue_trust_packet_generation", fake_enqueue)

    # First run's publish fails; the second must still be re-enqueued.
    reconcile_task.run_trust_packet_generation_reconcile.run(tenant_id="t1")
    assert ok == [stale[1].id]


def test_reconcile_swallows_session_errors(monkeypatch: Any) -> None:
    class _BoomCtx:
        def __enter__(self) -> Any:
            raise RuntimeError("db down")

        def __exit__(self, *_: Any) -> bool:
            return False

    monkeypatch.setattr(
        reconcile_task, "get_session_with_current_tenant", lambda: _BoomCtx()
    )
    monkeypatch.setattr(
        reconcile_task,
        "enqueue_trust_packet_generation",
        lambda **_k: (_ for _ in ()).throw(AssertionError("should not enqueue")),
    )

    # Must not raise — a failed tenant cycle should not crash the worker.
    reconcile_task.run_trust_packet_generation_reconcile.run(tenant_id="t1")
