import urllib.parse
from dataclasses import dataclass


@dataclass(frozen=True)
class PostgresConnectionUrl:
    user: str | None
    password: str | None
    host: str | None
    port: str | None
    database: str | None
    query: str
    query_params: dict[str, str]


@dataclass(frozen=True)
class RedisConnectionUrl:
    password: str | None
    host: str | None
    port: int | None
    database: int | None
    ssl: bool
    query_params: dict[str, str]


def parse_postgres_connection_url(url: str | None) -> PostgresConnectionUrl | None:
    if not url:
        return None

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must use postgres:// or postgresql://")

    return PostgresConnectionUrl(
        user=urllib.parse.unquote(parsed.username) if parsed.username else None,
        password=urllib.parse.unquote(parsed.password) if parsed.password else None,
        host=parsed.hostname,
        port=str(parsed.port) if parsed.port is not None else None,
        database=urllib.parse.unquote(parsed.path.lstrip("/")) or None,
        query=parsed.query,
        query_params=dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)),
    )


def parse_redis_connection_url(url: str | None) -> RedisConnectionUrl | None:
    if not url:
        return None

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"redis", "rediss"}:
        raise ValueError("Redis URL must use redis:// or rediss://")

    database = None
    if parsed.path and parsed.path != "/":
        database = int(parsed.path.lstrip("/"))

    return RedisConnectionUrl(
        password=urllib.parse.unquote(parsed.password) if parsed.password else None,
        host=parsed.hostname,
        port=parsed.port,
        database=database,
        ssl=parsed.scheme == "rediss",
        query_params=dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)),
    )
