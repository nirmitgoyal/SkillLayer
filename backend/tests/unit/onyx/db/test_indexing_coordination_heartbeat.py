"""Unit tests for ``IndexingCoordination.heartbeat_indicates_alive``.

This predicate guards the primary worker's startup orphan check against
false-canceling a long-running indexing attempt whose Celery STARTED state has
aged out of the Redis result backend under a short ``CELERY_RESULT_EXPIRES``. A
live docfetching/docprocessing task keeps advancing its Postgres heartbeat
independently of Redis, so a fresh heartbeat means "still alive" even when the
Celery ``AsyncResult`` has decayed back to ``PENDING``.
"""

from datetime import datetime
from datetime import timedelta
from datetime import timezone

from onyx.configs.constants import INDEXING_WORKER_HEARTBEAT_TIMEOUT
from onyx.db.indexing_coordination import IndexingCoordination
from onyx.db.models import IndexAttempt

_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def _attempt(
    *,
    heartbeat_counter: int,
    last_heartbeat_value: int,
    last_heartbeat_time: datetime | None,
) -> IndexAttempt:
    # In-memory ORM instance; the predicate only reads these three fields, so no
    # session or database round-trip is needed.
    return IndexAttempt(
        heartbeat_counter=heartbeat_counter,
        last_heartbeat_value=last_heartbeat_value,
        last_heartbeat_time=last_heartbeat_time,
    )


def test_counter_advanced_is_alive_even_with_stale_time() -> None:
    # The worker bumped the counter past the monitor's last sample — proof of
    # life regardless of how old last_heartbeat_time is. This is the case that
    # matters when the staleness monitor is itself restarting during a deploy.
    attempt = _attempt(
        heartbeat_counter=42,
        last_heartbeat_value=41,
        last_heartbeat_time=_NOW
        - timedelta(seconds=INDEXING_WORKER_HEARTBEAT_TIMEOUT * 5),
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is True


def test_counter_advanced_is_alive_with_no_recorded_time() -> None:
    # Monitor has not initialized last_heartbeat_time yet, but the worker thread
    # has already incremented the counter — still alive.
    attempt = _attempt(
        heartbeat_counter=1,
        last_heartbeat_value=0,
        last_heartbeat_time=None,
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is True


def test_recent_heartbeat_is_alive() -> None:
    # Counter steady (monitor just synced it) but observed advancing recently.
    attempt = _attempt(
        heartbeat_counter=10,
        last_heartbeat_value=10,
        last_heartbeat_time=_NOW - timedelta(seconds=60),
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is True


def test_stale_heartbeat_is_dead() -> None:
    # Counter frozen and last seen advancing longer ago than the timeout — the
    # worker is gone, so the attempt is a genuine orphan.
    attempt = _attempt(
        heartbeat_counter=10,
        last_heartbeat_value=10,
        last_heartbeat_time=_NOW
        - timedelta(seconds=INDEXING_WORKER_HEARTBEAT_TIMEOUT + 1),
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is False


def test_never_started_is_dead() -> None:
    # No advance and never observed (e.g. a task that got an id but never ran).
    attempt = _attempt(
        heartbeat_counter=0,
        last_heartbeat_value=0,
        last_heartbeat_time=None,
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is False


def test_timeout_boundary_is_dead() -> None:
    # Exactly at the timeout is not "within" the window (strict less-than).
    attempt = _attempt(
        heartbeat_counter=5,
        last_heartbeat_value=5,
        last_heartbeat_time=_NOW - timedelta(seconds=INDEXING_WORKER_HEARTBEAT_TIMEOUT),
    )
    assert IndexingCoordination.heartbeat_indicates_alive(attempt, _NOW) is False
