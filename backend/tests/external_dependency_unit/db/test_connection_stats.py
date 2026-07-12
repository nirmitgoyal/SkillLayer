import pytest

from onyx.background.celery.tasks.shared.tasks import monitor_db_connection_pressure
from onyx.db.connection_stats import get_role_connection_count
from onyx.db.engine.sql_engine import get_session_with_shared_schema
from onyx.db.engine.sql_engine import SqlEngine


@pytest.fixture(scope="module", autouse=True)
def _init_engine() -> None:
    SqlEngine.init_engine(pool_size=10, max_overflow=5)


def test_get_role_connection_count_is_positive_int() -> None:
    # Proves the pg_stat_activity SQL runs against a real role and returns a
    # sane value — at minimum this test's own connection is counted.
    with get_session_with_shared_schema() as db_session:
        count = get_role_connection_count(db_session)
    assert isinstance(count, int)
    assert count >= 1


def test_monitor_task_runs_without_error() -> None:
    # `.apply()` runs the task body synchronously in-process (no broker), which
    # exercises the full wiring: shared-schema session -> query -> evaluate ->
    # log. Asserting success proves the task does not raise against a real DB.
    result = monitor_db_connection_pressure.apply()
    assert result.successful()
