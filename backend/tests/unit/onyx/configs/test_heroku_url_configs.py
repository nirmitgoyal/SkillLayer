import importlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from types import ModuleType
from unittest.mock import patch

import pytest

HEROKU_ENV_KEYS = [
    "DATABASE_URL",
    "DB_READONLY_PASSWORD",
    "DB_READONLY_USER",
    "POSTGRES_DB",
    "POSTGRES_HOST",
    "POSTGRES_PASSWORD",
    "POSTGRES_PORT",
    "POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT",
    "POSTGRES_CONNECTION_WARMUP_SYNC_COUNT",
    "POSTGRES_SSL_MODE",
    "POSTGRES_URL_QUERY",
    "POSTGRES_USER",
    "REDIS_DB_NUMBER",
    "REDIS_HOST",
    "REDIS_PASSWORD",
    "REDIS_PORT",
    "REDIS_SSL",
    "REDIS_SSL_CERT_REQS",
    "REDIS_TLS_URL",
    "REDIS_URL",
]


def _reload_app_configs() -> ModuleType:
    import onyx.configs.app_configs as module

    return importlib.reload(module)


def _reload_sql_engine() -> ModuleType:
    _reload_app_configs()
    import onyx.db.engine.sql_engine as module

    return importlib.reload(module)


def _clear_heroku_env() -> None:
    for key in HEROKU_ENV_KEYS:
        os.environ.pop(key, None)


@pytest.fixture(autouse=True)
def restore_config_modules() -> Iterator[None]:
    yield
    _reload_sql_engine()


@contextmanager
def _heroku_env(env: dict[str, str]) -> Iterator[None]:
    with patch.dict(os.environ, {}, clear=False):
        _clear_heroku_env()
        os.environ.update(env)
        yield


def test_database_url_populates_postgres_defaults() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:p%40ss@db.example.com:5433/appdb?sslmode=require&channel_binding=require",
        }
    ):
        module = _reload_app_configs()

        assert module.POSTGRES_USER == "user"
        assert module.POSTGRES_PASSWORD == "p%40ss"
        assert module.POSTGRES_HOST == "db.example.com"
        assert module.POSTGRES_PORT == "5433"
        assert module.POSTGRES_DB == "appdb"
        assert module.POSTGRES_URL_QUERY == "sslmode=require&channel_binding=require"
        assert module.POSTGRES_SSL_MODE == "require"
        assert module.DB_READONLY_USER == "user"
        assert module.DB_READONLY_PASSWORD == "p%40ss"


def test_explicit_postgres_env_overrides_database_url() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://url_user:url_pass@url-db.example.com:5433/url_db?sslmode=require",
            "POSTGRES_USER": "explicit_user",
            "POSTGRES_PASSWORD": "explicit pass",
            "POSTGRES_HOST": "explicit-db.example.com",
            "POSTGRES_PORT": "6543",
            "POSTGRES_DB": "explicit_db",
        }
    ):
        module = _reload_app_configs()

        assert module.POSTGRES_USER == "explicit_user"
        assert module.POSTGRES_PASSWORD == "explicit+pass"
        assert module.POSTGRES_HOST == "explicit-db.example.com"
        assert module.POSTGRES_PORT == "6543"
        assert module.POSTGRES_DB == "explicit_db"
        assert module.DB_READONLY_USER == "url_user"
        assert module.DB_READONLY_PASSWORD == "url_pass"


def test_explicit_readonly_env_overrides_database_url() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://url_user:url_pass@url-db.example.com/url_db",
            "DB_READONLY_USER": "readonly_user",
            "DB_READONLY_PASSWORD": "readonly pass",
        }
    ):
        module = _reload_app_configs()

        assert module.DB_READONLY_USER == "readonly_user"
        assert module.DB_READONLY_PASSWORD == "readonly+pass"


def test_postgres_connection_warmup_counts_are_configurable() -> None:
    with _heroku_env(
        {
            "POSTGRES_CONNECTION_WARMUP_SYNC_COUNT": "1",
            "POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT": "0",
        }
    ):
        module = _reload_app_configs()

        assert module.POSTGRES_CONNECTION_WARMUP_SYNC_COUNT == 1
        assert module.POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT == 0


def test_build_connection_string_preserves_sync_query_and_app_name() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:pass@db.example.com/appdb?sslmode=require&channel_binding=require",
        }
    ):
        module = _reload_sql_engine()

        assert (
            module.build_connection_string(
                db_api=module.SYNC_DB_API,
                app_name="onyx_sync",
            )
            == "postgresql+psycopg2://user:pass@db.example.com:5432/appdb?sslmode=require&channel_binding=require&application_name=onyx_sync"
        )


def test_build_connection_string_adds_sync_app_name_without_existing_query() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:pass@db.example.com/appdb",
        }
    ):
        module = _reload_sql_engine()

        assert (
            module.build_connection_string(
                db_api=module.SYNC_DB_API,
                app_name="onyx_sync",
            )
            == "postgresql+psycopg2://user:pass@db.example.com:5432/appdb?application_name=onyx_sync"
        )


def test_build_connection_string_keeps_only_ssl_for_asyncpg() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:pass@db.example.com/appdb?sslmode=require&channel_binding=require&options=-csearch_path%3Dpublic%2Cpg_temp",
        }
    ):
        module = _reload_sql_engine()

        assert (
            module.build_connection_string(db_api=module.ASYNC_DB_API)
            == "postgresql+asyncpg://user:pass@db.example.com:5432/appdb?ssl=require"
        )


def test_postgres_url_query_env_overrides_database_url_query() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:pass@db.example.com/appdb?channel_binding=require",
            "POSTGRES_URL_QUERY": "sslmode=require&options=-csearch_path%3Dpublic%2Cpg_temp",
        }
    ):
        module = _reload_sql_engine()

        assert (
            module.build_connection_string(db_api=module.SYNC_DB_API)
            == "postgresql+psycopg2://user:pass@db.example.com:5432/appdb?sslmode=require&options=-csearch_path%3Dpublic%2Cpg_temp"
        )


def test_postgres_ssl_mode_env_adds_sslmode_when_database_url_has_no_query() -> None:
    with _heroku_env(
        {
            "DATABASE_URL": "postgres://user:pass@db.example.com/appdb",
            "POSTGRES_SSL_MODE": "require",
        }
    ):
        module = _reload_sql_engine()

        assert (
            module.build_connection_string(db_api=module.ASYNC_DB_API)
            == "postgresql+asyncpg://user:pass@db.example.com:5432/appdb?ssl=require"
        )


def test_redis_url_populates_non_tls_redis_defaults() -> None:
    with _heroku_env(
        {
            "REDIS_URL": "redis://:p%40ss@redis.example.com:6380/3?ssl_cert_reqs=optional",
        }
    ):
        module = _reload_app_configs()

        assert module.REDIS_SSL is False
        assert module.REDIS_HOST == "redis.example.com"
        assert module.REDIS_PORT == 6380
        assert module.REDIS_PASSWORD == "p@ss"
        assert module.REDIS_DB_NUMBER == 3
        assert module.REDIS_SSL_CERT_REQS == "optional"


def test_redis_url_populates_redis_defaults() -> None:
    with _heroku_env(
        {
            "REDIS_TLS_URL": "rediss://:p%40ss@redis.example.com:6380/2?ssl_cert_reqs=required",
        }
    ):
        module = _reload_app_configs()

        assert module.REDIS_SSL is True
        assert module.REDIS_HOST == "redis.example.com"
        assert module.REDIS_PORT == 6380
        assert module.REDIS_PASSWORD == "p@ss"
        assert module.REDIS_DB_NUMBER == 2
        assert module.REDIS_SSL_CERT_REQS == "required"


def test_explicit_redis_env_overrides_redis_url() -> None:
    with _heroku_env(
        {
            "REDIS_TLS_URL": "rediss://:url_pass@url-redis.example.com:6380/2?ssl_cert_reqs=required",
            "REDIS_SSL": "false",
            "REDIS_HOST": "explicit-redis.example.com",
            "REDIS_PORT": "6378",
            "REDIS_PASSWORD": "explicit pass",
            "REDIS_DB_NUMBER": "4",
            "REDIS_SSL_CERT_REQS": "optional",
        }
    ):
        module = _reload_app_configs()

        assert module.REDIS_SSL is False
        assert module.REDIS_HOST == "explicit-redis.example.com"
        assert module.REDIS_PORT == 6378
        assert module.REDIS_PASSWORD == "explicit pass"
        assert module.REDIS_DB_NUMBER == 4
        assert module.REDIS_SSL_CERT_REQS == "optional"
