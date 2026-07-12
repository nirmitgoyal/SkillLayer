import psycopg2
import pytest
from fastapi_users import exceptions
from sqlalchemy.exc import OperationalError

from ee.onyx.server.tenants import user_mapping


def _raise_operational_error() -> None:
    raise OperationalError(
        "SELECT 1",
        {},
        psycopg2.OperationalError("server closed the connection unexpectedly"),
    )


def test_get_tenant_id_for_email_propagates_db_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A transient DB OperationalError must NOT be flattened into
    UserNotExists.

    During the 2026-06-23 prod incident the catch-all disguised a DB
    connection outage as "user not found", which surfaced as a misleading 500
    on /me and looked like an auth bug. Genuine missing mappings still raise
    UserNotExists via the ``tenant_id is None`` check; connection failures must
    propagate as a retryable 5xx.
    """
    monkeypatch.setattr(user_mapping, "MULTI_TENANT", True)
    monkeypatch.setattr(
        user_mapping, "get_session_with_shared_schema", _raise_operational_error
    )

    with pytest.raises(OperationalError):
        user_mapping.get_tenant_id_for_email("someone@example.com")

    # Guard the exact regression: the DB error must not have become a 4xx.
    with pytest.raises(OperationalError) as exc_info:
        user_mapping.get_tenant_id_for_email("someone@example.com")
    assert not isinstance(exc_info.value, exceptions.UserNotExists)
