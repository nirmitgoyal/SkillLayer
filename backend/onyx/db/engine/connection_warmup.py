from sqlalchemy import text

from onyx.configs.app_configs import POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT
from onyx.configs.app_configs import POSTGRES_CONNECTION_WARMUP_SYNC_COUNT
from onyx.db.engine.async_sql_engine import get_sqlalchemy_async_engine
from onyx.db.engine.sql_engine import get_sqlalchemy_engine


async def warm_up_connections(
    sync_connections_to_warm_up: int | None = None,
    async_connections_to_warm_up: int | None = None,
) -> None:
    sync_connections_to_warm_up = (
        POSTGRES_CONNECTION_WARMUP_SYNC_COUNT
        if sync_connections_to_warm_up is None
        else sync_connections_to_warm_up
    )
    async_connections_to_warm_up = (
        POSTGRES_CONNECTION_WARMUP_ASYNC_COUNT
        if async_connections_to_warm_up is None
        else async_connections_to_warm_up
    )

    sync_postgres_engine = get_sqlalchemy_engine()
    connections = [
        sync_postgres_engine.connect() for _ in range(sync_connections_to_warm_up)
    ]
    for conn in connections:
        conn.execute(text("SELECT 1"))
    for conn in connections:
        conn.close()

    async_postgres_engine = get_sqlalchemy_async_engine()
    async_connections = [
        await async_postgres_engine.connect()
        for _ in range(async_connections_to_warm_up)
    ]
    for async_conn in async_connections:
        await async_conn.execute(text("SELECT 1"))
    for async_conn in async_connections:
        await async_conn.close()
