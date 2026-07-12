from typing import Any

import pytest

from onyx.db.engine import async_sql_engine


def test_async_engine_omits_ssl_connect_arg_when_no_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    fake_engine = object()
    monkeypatch.setattr(async_sql_engine, "_ASYNC_ENGINE", None)
    monkeypatch.setattr(
        async_sql_engine.SqlEngine,
        "get_app_name",
        staticmethod(lambda: "onyx"),
    )
    monkeypatch.setattr(
        async_sql_engine,
        "build_connection_string",
        lambda **_kwargs: "postgresql+asyncpg://user:pass@db/app",
    )
    monkeypatch.setattr(async_sql_engine, "create_ssl_context_if_iam", lambda: None)
    monkeypatch.setattr(async_sql_engine, "USE_IAM_AUTH", False)

    def fake_create_async_engine(
        connection_string: str,
        **kwargs: Any,
    ) -> object:
        captured["connection_string"] = connection_string
        captured["kwargs"] = kwargs
        return fake_engine

    monkeypatch.setattr(
        async_sql_engine,
        "create_async_engine",
        fake_create_async_engine,
    )

    assert async_sql_engine.get_sqlalchemy_async_engine() is fake_engine

    connect_args = captured["kwargs"]["connect_args"]
    assert connect_args["server_settings"] == {"application_name": "onyx_async"}
    assert connect_args["statement_cache_size"] == 0
    assert "ssl" not in connect_args


def test_async_engine_includes_ssl_connect_arg_when_context_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    fake_engine = object()
    ssl_context = object()
    monkeypatch.setattr(async_sql_engine, "_ASYNC_ENGINE", None)
    monkeypatch.setattr(
        async_sql_engine.SqlEngine,
        "get_app_name",
        staticmethod(lambda: "onyx"),
    )
    monkeypatch.setattr(
        async_sql_engine,
        "build_connection_string",
        lambda **_kwargs: "postgresql+asyncpg://user:pass@db/app",
    )
    monkeypatch.setattr(
        async_sql_engine,
        "create_ssl_context_if_iam",
        lambda: ssl_context,
    )
    monkeypatch.setattr(async_sql_engine, "USE_IAM_AUTH", False)

    def fake_create_async_engine(
        connection_string: str,
        **kwargs: Any,
    ) -> object:
        captured["connection_string"] = connection_string
        captured["kwargs"] = kwargs
        return fake_engine

    monkeypatch.setattr(
        async_sql_engine,
        "create_async_engine",
        fake_create_async_engine,
    )

    assert async_sql_engine.get_sqlalchemy_async_engine() is fake_engine

    connect_args = captured["kwargs"]["connect_args"]
    assert connect_args["ssl"] is ssl_context
    assert connect_args["statement_cache_size"] == 0
