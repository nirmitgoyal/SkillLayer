from typing import Any

import pytest

from onyx.db.engine import connection_warmup


class FakeSyncConnection:
    def __init__(self) -> None:
        self.execute_calls = 0
        self.close_calls = 0

    def execute(self, _statement: Any) -> None:
        self.execute_calls += 1

    def close(self) -> None:
        self.close_calls += 1


class FakeSyncEngine:
    def __init__(self) -> None:
        self.connections: list[FakeSyncConnection] = []

    def connect(self) -> FakeSyncConnection:
        connection = FakeSyncConnection()
        self.connections.append(connection)
        return connection


class FakeAsyncConnection:
    def __init__(self) -> None:
        self.execute_calls = 0
        self.close_calls = 0

    async def execute(self, _statement: Any) -> None:
        self.execute_calls += 1

    async def close(self) -> None:
        self.close_calls += 1


class FakeAsyncEngine:
    def __init__(self) -> None:
        self.connections: list[FakeAsyncConnection] = []

    async def connect(self) -> FakeAsyncConnection:
        connection = FakeAsyncConnection()
        self.connections.append(connection)
        return connection


@pytest.mark.asyncio
async def test_warm_up_connections_uses_configured_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sync_engine = FakeSyncEngine()
    async_engine = FakeAsyncEngine()
    monkeypatch.setattr(connection_warmup, "POSTGRES_CONNECTION_WARMUP_SYNC_COUNT", 2)
    monkeypatch.setattr(connection_warmup, "POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT", 1)
    monkeypatch.setattr(connection_warmup, "get_sqlalchemy_engine", lambda: sync_engine)
    monkeypatch.setattr(
        connection_warmup,
        "get_sqlalchemy_async_engine",
        lambda: async_engine,
    )

    await connection_warmup.warm_up_connections()

    assert len(sync_engine.connections) == 2
    assert [connection.execute_calls for connection in sync_engine.connections] == [
        1,
        1,
    ]
    assert [connection.close_calls for connection in sync_engine.connections] == [1, 1]
    assert len(async_engine.connections) == 1
    assert async_engine.connections[0].execute_calls == 1
    assert async_engine.connections[0].close_calls == 1


@pytest.mark.asyncio
async def test_warm_up_connections_allows_zero_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sync_engine = FakeSyncEngine()
    async_engine = FakeAsyncEngine()
    monkeypatch.setattr(connection_warmup, "get_sqlalchemy_engine", lambda: sync_engine)
    monkeypatch.setattr(
        connection_warmup,
        "get_sqlalchemy_async_engine",
        lambda: async_engine,
    )

    await connection_warmup.warm_up_connections(
        sync_connections_to_warm_up=0,
        async_connections_to_warm_up=0,
    )

    assert sync_engine.connections == []
    assert async_engine.connections == []
