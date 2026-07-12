import os
import re
import threading
import time
import urllib.parse
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException
from sqlalchemy import event
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.engine import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from onyx.configs.app_configs import DB_READONLY_PASSWORD
from onyx.configs.app_configs import DB_READONLY_USER
from onyx.configs.app_configs import LOG_POSTGRES_CONN_COUNTS
from onyx.configs.app_configs import LOG_POSTGRES_LATENCY
from onyx.configs.app_configs import PGBOUNCER_ENABLED
from onyx.configs.app_configs import PGBOUNCER_HOST
from onyx.configs.app_configs import PGBOUNCER_PORT
from onyx.configs.app_configs import POSTGRES_DB
from onyx.configs.app_configs import POSTGRES_HOST
from onyx.configs.app_configs import POSTGRES_PASSWORD
from onyx.configs.app_configs import POSTGRES_POOL_PRE_PING
from onyx.configs.app_configs import POSTGRES_POOL_RECYCLE
from onyx.configs.app_configs import POSTGRES_POOL_TIMEOUT
from onyx.configs.app_configs import POSTGRES_PORT
from onyx.configs.app_configs import POSTGRES_SSL_MODE
from onyx.configs.app_configs import POSTGRES_TCP_KEEPALIVES
from onyx.configs.app_configs import POSTGRES_TCP_KEEPALIVES_COUNT
from onyx.configs.app_configs import POSTGRES_TCP_KEEPALIVES_IDLE
from onyx.configs.app_configs import POSTGRES_TCP_KEEPALIVES_INTERVAL
from onyx.configs.app_configs import POSTGRES_URL_QUERY
from onyx.configs.app_configs import POSTGRES_USE_NULL_POOL
from onyx.configs.app_configs import POSTGRES_USER
from onyx.configs.constants import POSTGRES_UNKNOWN_APP_NAME
from onyx.db.engine.iam_auth import provide_iam_token
from onyx.server.utils import BasicAuthenticationError
from onyx.utils.logger import setup_logger
from shared_configs.configs import MULTI_TENANT
from shared_configs.configs import POSTGRES_DEFAULT_SCHEMA
from shared_configs.configs import POSTGRES_DEFAULT_SCHEMA_STANDARD_VALUE
from shared_configs.contextvars import CURRENT_TENANT_ID_CONTEXTVAR
from shared_configs.contextvars import get_current_tenant_id

# Moved is_valid_schema_name here to avoid circular import


logger = setup_logger()


# Schema name validation (moved here to avoid circular import)
SCHEMA_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_-]+$")


def is_valid_schema_name(name: str) -> bool:
    return SCHEMA_NAME_REGEX.match(name) is not None


# Layer-4 safety net: retry connection ACQUISITION once on a disconnect, before
# any caller statement runs (so a write transaction is never replayed). Bridges
# the ~1s window where the per-dyno PgBouncer is respawning (Layer 3) and the
# residual "server closed" race that PgBouncer's own server_check can't cover.
RECONNECT_BACKOFF_SECONDS: float = 0.5

_RETRYABLE_CONNECT_SUBSTRINGS = (
    "server closed the connection unexpectedly",
    "connection refused",
    "could not connect to server",
)


def _is_retryable_connect_error(engine: Engine, exc: BaseException) -> bool:
    if isinstance(exc, DBAPIError) and exc.connection_invalidated:
        return True
    orig = getattr(exc, "orig", exc)
    try:
        if isinstance(orig, Exception) and engine.dialect.is_disconnect(
            orig, None, None
        ):
            return True
    except Exception:
        pass
    message = str(getattr(exc, "orig", exc)).lower()
    return any(s in message for s in _RETRYABLE_CONNECT_SUBSTRINGS)


def connect_with_disconnect_retry(engine: Engine, attempts: int = 2) -> Connection:
    """Acquire a pooled connection, retrying once on a transient disconnect.

    Pre-yield only: callers invoke this to OPEN a connection, before running any
    statements, so retrying is always safe (no transaction is replayed).
    """
    last_exc: BaseException | None = None
    for attempt in range(attempts):
        try:
            return engine.connect()
        except Exception as exc:  # noqa: BLE001 - re-raised below if not retryable
            if attempt == attempts - 1 or not _is_retryable_connect_error(engine, exc):
                raise
            last_exc = exc
            logger.warning(
                "DB connect disconnect (attempt %d/%d), retrying after %.1fs: %s",
                attempt + 1,
                attempts,
                RECONNECT_BACKOFF_SECONDS,
                exc,
            )
            time.sleep(RECONNECT_BACKOFF_SECONDS)
    assert last_exc is not None
    raise last_exc


SYNC_DB_API = "psycopg2"
ASYNC_DB_API = "asyncpg"

# why isn't this in configs?
USE_IAM_AUTH = os.getenv("USE_IAM_AUTH", "False").lower() == "true"


def psycopg2_keepalive_connect_args() -> dict[str, int]:
    """libpq client-side TCP keepalive parameters for the sync engine.

    Returns an empty dict when keepalives are disabled. See the docstring
    on `POSTGRES_TCP_KEEPALIVES` in `app_configs.py` for the motivation.
    """
    if not POSTGRES_TCP_KEEPALIVES:
        return {}
    return {
        "keepalives": 1,
        "keepalives_idle": POSTGRES_TCP_KEEPALIVES_IDLE,
        "keepalives_interval": POSTGRES_TCP_KEEPALIVES_INTERVAL,
        "keepalives_count": POSTGRES_TCP_KEEPALIVES_COUNT,
    }


def _merge_psycopg2_connect_args(
    extra_engine_kwargs: dict[str, Any],
) -> dict[str, Any] | None:
    """Build the final psycopg2 ``connect_args`` for engine init.

    Pops any caller-supplied ``connect_args`` from ``extra_engine_kwargs``
    so the subsequent ``.update()`` of engine kwargs doesn't overwrite the
    merged value. Caller-supplied entries win on key conflicts.
    """
    caller_connect_args = extra_engine_kwargs.pop("connect_args", None) or {}
    merged: dict[str, Any] = {
        **psycopg2_keepalive_connect_args(),
        **caller_connect_args,
    }
    return merged or None


def _postgres_url_query_for_db_api(
    db_api: str, app_name: str | None, via_pooler: bool = False
) -> str:
    params = urllib.parse.parse_qsl(POSTGRES_URL_QUERY, keep_blank_values=True)
    if POSTGRES_SSL_MODE and not any(key == "sslmode" for key, _ in params):
        params.append(("sslmode", POSTGRES_SSL_MODE))

    if via_pooler:
        # The client→PgBouncer hop is a plaintext localhost socket: the bouncer
        # listener has no client TLS (auth_type=md5), so an inherited
        # `sslmode=require` fails with "server does not support SSL, but SSL was
        # required", and a transaction-pooled bouncer can't honor per-connection
        # libpq startup `options` (e.g. search_path). Drop both and force SSL
        # off for the local hop. Upstream TLS is enforced separately by the
        # bouncer (`server_tls_sslmode=require`); tenant schema scoping is
        # per-statement via SQLAlchemy schema_translate_map, not a
        # connection-level search_path.
        params = [(k, v) for k, v in params if k not in ("sslmode", "options")]
        params.append(("sslmode", "disable"))

    if db_api == ASYNC_DB_API:
        # asyncpg does not understand libpq-only options such as channel_binding.
        # Keep SSL intent as SQLAlchemy's asyncpg `ssl` kwarg and drop the rest.
        params = [("ssl", value) for key, value in params if key == "sslmode" and value]
    elif app_name:
        params.append(("application_name", app_name))

    return urllib.parse.urlencode(params)


def build_connection_string(
    *,
    db_api: str = ASYNC_DB_API,
    user: str = POSTGRES_USER,
    password: str = POSTGRES_PASSWORD,
    host: str = POSTGRES_HOST,
    port: str = POSTGRES_PORT,
    db: str = POSTGRES_DB,
    app_name: str | None = None,
    use_iam_auth: bool = USE_IAM_AUTH,
    region: str = "us-west-2",  # noqa: ARG001
    use_pooler: bool = False,
) -> str:
    # Route app engines through the local PgBouncer when enabled. Carve-out
    # paths (alembic, cache lock) pass use_pooler=False and stay direct.
    routing_via_pooler = use_pooler and PGBOUNCER_ENABLED
    if routing_via_pooler:
        host = PGBOUNCER_HOST
        port = PGBOUNCER_PORT

    if use_iam_auth:
        base_conn_str = f"postgresql+{db_api}://{user}@{host}:{port}/{db}"
    else:
        base_conn_str = f"postgresql+{db_api}://{user}:{password}@{host}:{port}/{db}"

    query = _postgres_url_query_for_db_api(
        db_api, app_name, via_pooler=routing_via_pooler
    )
    return f"{base_conn_str}?{query}" if query else base_conn_str


if LOG_POSTGRES_LATENCY:

    @event.listens_for(Engine, "before_cursor_execute")
    def before_cursor_execute(
        conn,
        cursor,  # noqa: ARG001
        statement,  # noqa: ARG001
        parameters,  # noqa: ARG001
        context,  # noqa: ARG001
        executemany,  # noqa: ARG001
    ):
        conn.info["query_start_time"] = time.time()

    @event.listens_for(Engine, "after_cursor_execute")
    def after_cursor_execute(
        conn,
        cursor,  # noqa: ARG001
        statement,
        parameters,  # noqa: ARG001
        context,  # noqa: ARG001
        executemany,  # noqa: ARG001
    ):
        total_time = time.time() - conn.info["query_start_time"]
        if total_time > 0.1:
            logger.debug(
                "Query Complete: %s\n\nTotal Time: %s seconds",
                statement,
                format(total_time, ".4f"),
            )


if LOG_POSTGRES_CONN_COUNTS:
    checkout_count = 0
    checkin_count = 0

    @event.listens_for(Engine, "checkout")
    def log_checkout(
        dbapi_connection,  # noqa: ARG001
        connection_record,  # noqa: ARG001
        connection_proxy,
    ):
        global checkout_count
        checkout_count += 1

        active_connections = connection_proxy._pool.checkedout()
        idle_connections = connection_proxy._pool.checkedin()
        pool_size = connection_proxy._pool.size()
        logger.debug(
            "Connection Checkout\n"
            "Active Connections: %s;\n"
            "Idle: %s;\n"
            "Pool Size: %s;\n"
            "Total connection checkouts: %s",
            active_connections,
            idle_connections,
            pool_size,
            checkout_count,
        )

    @event.listens_for(Engine, "checkin")
    def log_checkin(dbapi_connection, connection_record):  # noqa: ARG001
        global checkin_count
        checkin_count += 1
        logger.debug("Total connection checkins: %s", checkin_count)


class SqlEngine:
    _engine: Engine | None = None
    _readonly_engine: Engine | None = None
    _lock: threading.Lock = threading.Lock()
    _readonly_lock: threading.Lock = threading.Lock()
    _app_name: str = POSTGRES_UNKNOWN_APP_NAME

    @classmethod
    def init_engine(
        cls,
        pool_size: int,
        # is really `pool_max_overflow`, but calling it `max_overflow` to stay consistent with SQLAlchemy
        max_overflow: int,
        app_name: str | None = None,  # noqa: ARG003
        db_api: str = SYNC_DB_API,
        use_iam: bool = USE_IAM_AUTH,
        connection_string: str | None = None,
        use_pooler: bool = True,
        **extra_engine_kwargs: Any,
    ) -> None:
        """NOTE: enforce that pool_size and pool_max_overflow are passed in. These are
        important args, and if incorrectly specified, we have run into hitting the pool
        limit / using too many connections and overwhelming the database.

        Specifying connection_string directly will cause some of the other parameters
        to be ignored.
        """
        with cls._lock:
            if cls._engine:
                return

            if not connection_string:
                connection_string = build_connection_string(
                    db_api=db_api,
                    app_name=cls._app_name + "_sync",
                    use_iam_auth=use_iam,
                    use_pooler=use_pooler,
                )

            # Start with base kwargs that are valid for all pool types
            final_engine_kwargs: dict[str, Any] = {}

            # Seed psycopg2 client-side TCP keepalives so the kernel keeps
            # the TCP path to PgBouncer warm and detects dead sockets
            # before the next query — without this, a long inter-query gap
            # (e.g. minutes of embedding + vector-db writes between
            # docprocessing batches) lets the pooler reap the server-side
            # connection and the next SELECT fails mid-flight.
            # Only relevant for the sync psycopg2 engine; asyncpg doesn't
            # accept libpq-style keepalive params.
            if db_api == SYNC_DB_API:
                merged_connect_args = _merge_psycopg2_connect_args(extra_engine_kwargs)
                if merged_connect_args is not None:
                    final_engine_kwargs["connect_args"] = merged_connect_args

            if POSTGRES_USE_NULL_POOL:
                # if null pool is specified, then we need to make sure that
                # we remove any passed in kwargs related to pool size that would
                # cause the initialization to fail
                final_engine_kwargs.update(extra_engine_kwargs)

                final_engine_kwargs["poolclass"] = pool.NullPool
                if "pool_size" in final_engine_kwargs:
                    del final_engine_kwargs["pool_size"]
                if "max_overflow" in final_engine_kwargs:
                    del final_engine_kwargs["max_overflow"]
            else:
                final_engine_kwargs["pool_size"] = pool_size
                final_engine_kwargs["max_overflow"] = max_overflow
                final_engine_kwargs["pool_pre_ping"] = POSTGRES_POOL_PRE_PING
                final_engine_kwargs["pool_recycle"] = POSTGRES_POOL_RECYCLE
                final_engine_kwargs["pool_timeout"] = POSTGRES_POOL_TIMEOUT

                # any passed in kwargs override the defaults
                final_engine_kwargs.update(extra_engine_kwargs)

            logger.info("Creating engine with kwargs: %s", final_engine_kwargs)
            # echo=True here for inspecting all emitted db queries
            engine = create_engine(connection_string, **final_engine_kwargs)

            if use_iam:
                event.listen(engine, "do_connect", provide_iam_token)

            cls._engine = engine

    @classmethod
    def init_readonly_engine(
        cls,
        pool_size: int,
        # is really `pool_max_overflow`, but calling it `max_overflow` to stay consistent with SQLAlchemy
        max_overflow: int,
        **extra_engine_kwargs: Any,
    ) -> None:
        """NOTE: enforce that pool_size and pool_max_overflow are passed in. These are
        important args, and if incorrectly specified, we have run into hitting the pool
        limit / using too many connections and overwhelming the database."""
        with cls._readonly_lock:
            if cls._readonly_engine:
                return

            if not DB_READONLY_USER or not DB_READONLY_PASSWORD:
                raise ValueError(
                    "Custom database user credentials not configured in environment variables"
                )

            # Build connection string with custom user
            connection_string = build_connection_string(
                user=DB_READONLY_USER,
                password=DB_READONLY_PASSWORD,
                use_iam_auth=False,  # Custom users typically don't use IAM auth
                db_api=SYNC_DB_API,  # Explicitly use sync DB API
            )

            # Start with base kwargs that are valid for all pool types
            final_engine_kwargs: dict[str, Any] = {}

            # Readonly engine is always sync psycopg2 — seed keepalives the
            # same way as the primary sync engine. See `init_engine`.
            merged_connect_args = _merge_psycopg2_connect_args(extra_engine_kwargs)
            if merged_connect_args is not None:
                final_engine_kwargs["connect_args"] = merged_connect_args

            if POSTGRES_USE_NULL_POOL:
                # if null pool is specified, then we need to make sure that
                # we remove any passed in kwargs related to pool size that would
                # cause the initialization to fail
                final_engine_kwargs.update(extra_engine_kwargs)

                final_engine_kwargs["poolclass"] = pool.NullPool
                if "pool_size" in final_engine_kwargs:
                    del final_engine_kwargs["pool_size"]
                if "max_overflow" in final_engine_kwargs:
                    del final_engine_kwargs["max_overflow"]
            else:
                final_engine_kwargs["pool_size"] = pool_size
                final_engine_kwargs["max_overflow"] = max_overflow
                final_engine_kwargs["pool_pre_ping"] = POSTGRES_POOL_PRE_PING
                final_engine_kwargs["pool_recycle"] = POSTGRES_POOL_RECYCLE
                final_engine_kwargs["pool_timeout"] = POSTGRES_POOL_TIMEOUT

                # any passed in kwargs override the defaults
                final_engine_kwargs.update(extra_engine_kwargs)

            logger.info("Creating engine with kwargs: %s", final_engine_kwargs)
            # echo=True here for inspecting all emitted db queries
            engine = create_engine(connection_string, **final_engine_kwargs)

            if USE_IAM_AUTH:
                event.listen(engine, "do_connect", provide_iam_token)

            cls._readonly_engine = engine

    @classmethod
    def get_engine(cls) -> Engine:
        if not cls._engine:
            raise RuntimeError("Engine not initialized. Must call init_engine first.")
        return cls._engine

    @classmethod
    def get_readonly_engine(cls) -> Engine:
        if not cls._readonly_engine:
            raise RuntimeError(
                "Readonly engine not initialized. Must call init_readonly_engine first."
            )
        return cls._readonly_engine

    @classmethod
    def set_app_name(cls, app_name: str) -> None:
        cls._app_name = app_name

    @classmethod
    def get_app_name(cls) -> str:
        if not cls._app_name:
            return ""
        return cls._app_name

    @classmethod
    def reset_engine(cls) -> None:
        with cls._lock:
            if cls._engine:
                cls._engine.dispose()
                cls._engine = None

    @classmethod
    @contextmanager
    def scoped_engine(cls, **init_kwargs: Any) -> Generator[None, None, None]:
        """Context manager that initializes the engine and guarantees cleanup."""
        cls.init_engine(**init_kwargs)
        try:
            yield
        finally:
            cls.reset_engine()


def get_sqlalchemy_engine() -> Engine:
    return SqlEngine.get_engine()


_DIRECT_SYNC_ENGINE: Engine | None = None
_DIRECT_SYNC_ENGINE_LOCK = threading.Lock()


def get_direct_sqlalchemy_engine() -> Engine:
    """Direct (non-PgBouncer) sync engine for session-state-dependent paths
    such as session-scoped advisory locks. Uses NullPool so it never holds
    idle direct connections against the Postgres role's connection budget.
    """
    global _DIRECT_SYNC_ENGINE
    if _DIRECT_SYNC_ENGINE is None:
        with _DIRECT_SYNC_ENGINE_LOCK:
            if _DIRECT_SYNC_ENGINE is None:
                connection_string = build_connection_string(
                    db_api=SYNC_DB_API,
                    app_name=SqlEngine.get_app_name() + "_direct",
                    use_iam_auth=USE_IAM_AUTH,
                    use_pooler=False,
                )
                _DIRECT_SYNC_ENGINE = create_engine(
                    connection_string,
                    poolclass=pool.NullPool,
                    pool_pre_ping=POSTGRES_POOL_PRE_PING,
                )
                if USE_IAM_AUTH:
                    event.listen(_DIRECT_SYNC_ENGINE, "do_connect", provide_iam_token)
    return _DIRECT_SYNC_ENGINE


def get_readonly_sqlalchemy_engine() -> Engine:
    return SqlEngine.get_readonly_engine()


@contextmanager
def get_session_with_current_tenant() -> Generator[Session, None, None]:
    """Standard way to get a DB session."""
    tenant_id = get_current_tenant_id()
    with get_session_with_tenant(tenant_id=tenant_id) as session:
        yield session


@contextmanager
def get_session_with_current_tenant_if_none(
    session: Session | None,
) -> Generator[Session, None, None]:
    if session is None:
        tenant_id = get_current_tenant_id()
        with get_session_with_tenant(tenant_id=tenant_id) as session:
            yield session
    else:
        yield session


# Used in multi tenant mode when need to refer to the shared `public` schema
@contextmanager
def get_session_with_shared_schema() -> Generator[Session, None, None]:
    token = CURRENT_TENANT_ID_CONTEXTVAR.set(POSTGRES_DEFAULT_SCHEMA)
    with get_session_with_tenant(tenant_id=POSTGRES_DEFAULT_SCHEMA) as session:
        yield session
    CURRENT_TENANT_ID_CONTEXTVAR.reset(token)


def _safe_close_session(session: Session) -> None:
    """Close a session, catching connection-closed errors during cleanup.

    Long-running operations (e.g. multi-model LLM loops) can hold a session
    open for minutes.  If the underlying connection is dropped by cloud
    infrastructure (load-balancer timeouts, PgBouncer, idle-in-transaction
    timeouts, etc.), the implicit rollback in Session.close() raises
    OperationalError or InterfaceError.  Since the work is already complete,
    we log and move on — SQLAlchemy internally invalidates the connection
    for pool recycling.
    """
    try:
        session.close()
    except DBAPIError:
        logger.warning(
            "DB connection lost during session cleanup — the connection will be invalidated and recycled by the pool."
        )


@contextmanager
def get_session_with_tenant(
    *, tenant_id: str, use_pooler: bool = True
) -> Generator[Session, None, None]:
    """
    Generate a database session for a specific tenant.

    use_pooler=False binds to the direct (non-PgBouncer) engine — required for
    session-state-dependent paths like session-scoped advisory locks.
    """
    engine = get_sqlalchemy_engine() if use_pooler else get_direct_sqlalchemy_engine()

    if not is_valid_schema_name(tenant_id):
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    # no need to use the schema translation map for self-hosted + default schema
    if not MULTI_TENANT and tenant_id == POSTGRES_DEFAULT_SCHEMA_STANDARD_VALUE:
        session = Session(bind=engine, expire_on_commit=False)
        try:
            yield session
        finally:
            _safe_close_session(session)
        return

    # Create connection with schema translation to handle querying the right schema
    schema_translate_map = {None: tenant_id}
    with connect_with_disconnect_retry(engine).execution_options(
        schema_translate_map=schema_translate_map
    ) as connection:
        session = Session(bind=connection, expire_on_commit=False)
        try:
            yield session
        finally:
            _safe_close_session(session)


def get_session() -> Generator[Session, None, None]:
    """For use w/ Depends for FastAPI endpoints.

    Has some additional validation, and likely should be merged
    with get_session_with_current_tenant in the future."""
    tenant_id = get_current_tenant_id()
    if tenant_id == POSTGRES_DEFAULT_SCHEMA and MULTI_TENANT:
        raise BasicAuthenticationError(detail="User must authenticate")

    if not is_valid_schema_name(tenant_id):
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    with get_session_with_current_tenant() as db_session:
        yield db_session


@contextmanager
def get_db_readonly_user_session_with_current_tenant() -> Generator[
    Session, None, None
]:
    """
    Generate a database session using a custom database user for the current tenant.
    The custom user credentials are obtained from environment variables.
    """
    tenant_id = get_current_tenant_id()

    readonly_engine = get_readonly_sqlalchemy_engine()

    if not is_valid_schema_name(tenant_id):
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    # no need to use the schema translation map for self-hosted + default schema
    if not MULTI_TENANT and tenant_id == POSTGRES_DEFAULT_SCHEMA_STANDARD_VALUE:
        with Session(readonly_engine, expire_on_commit=False) as session:
            yield session
        return

    schema_translate_map = {None: tenant_id}
    with readonly_engine.connect().execution_options(
        schema_translate_map=schema_translate_map
    ) as connection:
        with Session(bind=connection, expire_on_commit=False) as session:
            yield session
