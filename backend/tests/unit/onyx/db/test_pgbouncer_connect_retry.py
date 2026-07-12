import asyncio

import pytest
from sqlalchemy.exc import DBAPIError

import onyx.db.engine.async_sql_engine as async_sql_engine
import onyx.db.engine.sql_engine as sql_engine


def _dbapi_error(message: str, *, invalidated: bool = False) -> DBAPIError:
    """Build a DBAPIError whose `.orig` stringifies to `message`.

    Built via DBAPIError.instance (not the OperationalError constructor, whose
    first positional is `message`, not `statement` — easy to mis-wire).
    """
    return DBAPIError.instance(
        "SELECT 1",
        {},
        Exception(message),
        Exception,
        connection_invalidated=invalidated,
    )


class _FakeEngine:
    """Engine whose .connect() raises a scripted sequence, then returns a sentinel."""

    def __init__(self, errors):
        self._errors = list(errors)
        self.connect_calls = 0
        self.dialect = type(
            "D", (), {"is_disconnect": staticmethod(lambda *_: False)}
        )()

    def connect(self):
        self.connect_calls += 1
        if self._errors:
            raise self._errors.pop(0)
        return "LIVE_CONNECTION"


def test_retries_once_on_disconnect_then_succeeds(monkeypatch):
    monkeypatch.setattr(sql_engine.time, "sleep", lambda _s: None)
    engine = _FakeEngine(
        [_dbapi_error("server closed the connection unexpectedly", invalidated=True)]
    )
    conn = sql_engine.connect_with_disconnect_retry(engine, attempts=2)
    assert conn == "LIVE_CONNECTION"
    assert engine.connect_calls == 2


def test_does_not_retry_non_disconnect_error(monkeypatch):
    monkeypatch.setattr(sql_engine.time, "sleep", lambda _s: None)
    engine = _FakeEngine([_dbapi_error("permission denied for table users")])
    with pytest.raises(DBAPIError):
        sql_engine.connect_with_disconnect_retry(engine, attempts=2)
    assert engine.connect_calls == 1  # no retry


def test_gives_up_after_attempts(monkeypatch):
    monkeypatch.setattr(sql_engine.time, "sleep", lambda _s: None)
    engine = _FakeEngine(
        [
            _dbapi_error("server closed the connection unexpectedly", invalidated=True),
            _dbapi_error("server closed the connection unexpectedly", invalidated=True),
        ]
    )
    with pytest.raises(DBAPIError):
        sql_engine.connect_with_disconnect_retry(engine, attempts=2)
    assert engine.connect_calls == 2


def test_connection_refused_string_is_retryable(monkeypatch):
    monkeypatch.setattr(sql_engine.time, "sleep", lambda _s: None)
    # connect-time refusal during a pgbouncer respawn: not connection_invalidated,
    # matched by the substring fallback instead.
    engine = _FakeEngine([_dbapi_error("connection refused")])
    conn = sql_engine.connect_with_disconnect_retry(engine, attempts=2)
    assert conn == "LIVE_CONNECTION"
    assert engine.connect_calls == 2


class _FakeAsyncEngine:
    """Async engine whose .connect() raises a scripted sequence, then a sentinel.

    Carries a `.sync_engine` with a `.dialect`, because the helper passes
    `engine.sync_engine` into `_is_retryable_connect_error`.
    """

    def __init__(self, errors):
        self._errors = list(errors)
        self.connect_calls = 0
        dialect = type("D", (), {"is_disconnect": staticmethod(lambda *_: False)})()
        self.sync_engine = type("S", (), {"dialect": dialect})()

    async def connect(self):
        self.connect_calls += 1
        if self._errors:
            raise self._errors.pop(0)
        return "LIVE_ASYNC_CONNECTION"


def test_async_retries_once_on_disconnect(monkeypatch):
    async def _no_sleep(_s):
        return None

    monkeypatch.setattr(async_sql_engine.asyncio, "sleep", _no_sleep)
    engine = _FakeAsyncEngine(
        [_dbapi_error("server closed the connection unexpectedly", invalidated=True)]
    )
    conn = asyncio.run(
        async_sql_engine.async_connect_with_disconnect_retry(engine, attempts=2)
    )
    assert conn == "LIVE_ASYNC_CONNECTION"
    assert engine.connect_calls == 2


def test_async_does_not_retry_non_disconnect(monkeypatch):
    async def _no_sleep(_s):
        return None

    monkeypatch.setattr(async_sql_engine.asyncio, "sleep", _no_sleep)
    engine = _FakeAsyncEngine([_dbapi_error("permission denied for table users")])
    with pytest.raises(DBAPIError):
        asyncio.run(
            async_sql_engine.async_connect_with_disconnect_retry(engine, attempts=2)
        )
    assert engine.connect_calls == 1
