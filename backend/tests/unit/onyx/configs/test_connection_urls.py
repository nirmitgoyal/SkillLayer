import pytest

from onyx.configs.connection_urls import parse_postgres_connection_url
from onyx.configs.connection_urls import parse_redis_connection_url


def test_parse_postgres_connection_url_preserves_components_and_query() -> None:
    parsed = parse_postgres_connection_url(
        "postgres://user:p%40ss@db.example.com:5433/appdb?sslmode=require&channel_binding=require"
    )

    assert parsed is not None
    assert parsed.user == "user"
    assert parsed.password == "p@ss"
    assert parsed.host == "db.example.com"
    assert parsed.port == "5433"
    assert parsed.database == "appdb"
    assert parsed.query == "sslmode=require&channel_binding=require"
    assert parsed.query_params == {
        "sslmode": "require",
        "channel_binding": "require",
    }


def test_parse_postgres_connection_url_empty_url_returns_none() -> None:
    assert parse_postgres_connection_url(None) is None
    assert parse_postgres_connection_url("") is None


def test_parse_postgres_connection_url_rejects_non_postgres_scheme() -> None:
    with pytest.raises(ValueError):
        parse_postgres_connection_url("mysql://user:pass@db.example.com/appdb")


def test_parse_redis_connection_url_reads_tls_password_and_db() -> None:
    parsed = parse_redis_connection_url(
        "rediss://:p%40ss@redis.example.com:6380/2?ssl_cert_reqs=required"
    )

    assert parsed is not None
    assert parsed.password == "p@ss"
    assert parsed.host == "redis.example.com"
    assert parsed.port == 6380
    assert parsed.database == 2
    assert parsed.ssl is True
    assert parsed.query_params == {"ssl_cert_reqs": "required"}


def test_parse_redis_connection_url_rejects_non_redis_scheme() -> None:
    with pytest.raises(ValueError):
        parse_redis_connection_url("https://redis.example.com")


def test_parse_redis_connection_url_empty_url_returns_none() -> None:
    assert parse_redis_connection_url(None) is None
    assert parse_redis_connection_url("") is None


def test_parse_redis_connection_url_rejects_invalid_database_path() -> None:
    with pytest.raises(ValueError):
        parse_redis_connection_url("redis://redis.example.com/not-a-number")
