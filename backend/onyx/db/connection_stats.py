from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.orm import Session


class ConnectionPressureResult(NamedTuple):
    count: int
    threshold: int
    is_warning: bool
    message: str


def get_role_connection_count(db_session: Session) -> int:
    """Count live backend connections held by the current Postgres role.

    Filters `pg_stat_activity` to `current_user` (the connected role), which on
    the capped Heroku role reflects usage against the 40-connection cap. The
    count includes the ~1 transient connection running this query itself.
    """
    return int(
        db_session.execute(
            text("SELECT count(*) FROM pg_stat_activity WHERE usename = current_user")
        ).scalar_one()
    )


def evaluate_connection_pressure(
    count: int, threshold: int
) -> ConnectionPressureResult:
    """Pure decision: is the role connection count over the warn threshold?

    Emits the same greppable message in both cases; only the intended log level
    differs (WARNING when strictly over threshold, INFO otherwise).
    """
    return ConnectionPressureResult(
        count=count,
        threshold=threshold,
        is_warning=count > threshold,
        message=f"db_connection_pressure count={count} threshold={threshold}",
    )
