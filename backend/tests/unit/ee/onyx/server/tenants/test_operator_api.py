import asyncio
import datetime
import types
from contextlib import contextmanager
from typing import cast
from unittest.mock import AsyncMock
from unittest.mock import MagicMock

import pytest
import requests
from fastapi import BackgroundTasks
from fastapi import HTTPException

from ee.onyx.server.tenants import operator_api
from onyx.db.enums import CompanyStatus
from onyx.db.enums import InviteEmailStatus
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

OPERATOR = cast(User, types.SimpleNamespace(email="op@hq.com"))


def _resend_error(message: str) -> requests.HTTPError:
    """A Resend send failure as it reaches the caller: an HTTPError whose
    reason lives in the response body (str(exc) alone is just the status line)."""
    err = requests.HTTPError()
    err.response = cast(requests.Response, MagicMock(text=message))
    return err


def _company(
    status: CompanyStatus = CompanyStatus.PROVISIONING,
    tenant_id: str = "tenant_abc",
    email: str = "admin@acme.com",
    invite_email_status: InviteEmailStatus = InviteEmailStatus.PENDING,
    invite_email_error: str | None = None,
) -> types.SimpleNamespace:
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    return types.SimpleNamespace(
        tenant_id=tenant_id,
        company_name="Acme",
        admin_email=email,
        status=status,
        invite_email_status=invite_email_status,
        invite_email_error=invite_email_error,
        created_by="op@hq.com",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def fake_db(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    db = MagicMock()

    @contextmanager
    def _cm():  # type: ignore[no-untyped-def]
        yield db

    monkeypatch.setattr(operator_api, "get_session_with_shared_schema", _cm)
    return db


def test_invite_returns_provisioning_without_awaiting_provisioning(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    """Invite returns the PROVISIONING row fast and defers the ~50s provision to
    a background task -- otherwise Heroku H12s the request at 30s."""
    monkeypatch.setattr(
        operator_api, "user_owns_a_tenant", MagicMock(return_value=False)
    )
    monkeypatch.setattr(
        operator_api,
        "get_company_by_admin_email",
        MagicMock(return_value=None),
    )
    monkeypatch.setattr(
        operator_api,
        "create_company",
        MagicMock(return_value=_company(CompanyStatus.PROVISIONING)),
    )
    provision = AsyncMock()
    monkeypatch.setattr(operator_api, "provision_tenant", provision)

    bg = BackgroundTasks()
    req = operator_api.InviteCompanyRequest(
        company_name="Acme", admin_email="Admin@Acme.com"
    )
    result = asyncio.run(
        operator_api.invite_company(req, background_tasks=bg, operator=OPERATOR)
    )

    assert result.status == CompanyStatus.PROVISIONING
    # Provisioning is deferred, not run inline.
    provision.assert_not_awaited()
    assert len(bg.tasks) == 1


def test_invite_duplicate_company_rejected_with_conflict(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    """A second invite for the same admin_email is rejected the moment the first
    request's PROVISIONING row exists -- before its user-tenant mapping commits
    (the TOCTOU `user_owns_a_tenant` alone can't catch)."""
    monkeypatch.setattr(
        operator_api, "user_owns_a_tenant", MagicMock(return_value=False)
    )
    monkeypatch.setattr(
        operator_api,
        "get_company_by_admin_email",
        MagicMock(return_value=_company(CompanyStatus.PROVISIONING)),
    )
    create = MagicMock()
    monkeypatch.setattr(operator_api, "create_company", create)
    provision = AsyncMock()
    monkeypatch.setattr(operator_api, "provision_tenant", provision)

    bg = BackgroundTasks()
    req = operator_api.InviteCompanyRequest(
        company_name="Acme", admin_email="a@acme.com"
    )
    with pytest.raises(OnyxError) as exc:
        asyncio.run(
            operator_api.invite_company(req, background_tasks=bg, operator=OPERATOR)
        )

    assert exc.value.error_code is OnyxErrorCode.CONFLICT
    create.assert_not_called()
    provision.assert_not_awaited()
    assert len(bg.tasks) == 0


def test_invite_conflict_when_email_owns_tenant(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(
        operator_api, "user_owns_a_tenant", MagicMock(return_value=True)
    )
    create = MagicMock()
    monkeypatch.setattr(operator_api, "create_company", create)
    provision = AsyncMock()
    monkeypatch.setattr(operator_api, "provision_tenant", provision)

    bg = BackgroundTasks()
    req = operator_api.InviteCompanyRequest(
        company_name="Acme", admin_email="a@acme.com"
    )
    with pytest.raises(OnyxError) as exc:
        asyncio.run(
            operator_api.invite_company(req, background_tasks=bg, operator=OPERATOR)
        )

    assert exc.value.error_code is OnyxErrorCode.CONFLICT
    create.assert_not_called()
    provision.assert_not_awaited()
    assert len(bg.tasks) == 0


def test_background_runner_marks_failed_on_exception(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    """The background wrapper must catch any failure and mark the row FAILED so
    the retry endpoint can recover it -- nothing else catches the re-raise once
    provisioning is off the request path."""
    monkeypatch.setattr(
        operator_api,
        "_provision_and_activate",
        AsyncMock(side_effect=OnyxError(OnyxErrorCode.INTERNAL_ERROR, "boom")),
    )
    set_status = MagicMock(return_value=_company(CompanyStatus.FAILED))
    monkeypatch.setattr(operator_api, "set_company_status", set_status)

    # Must not raise -- the wrapper swallows after marking FAILED.
    asyncio.run(
        operator_api._run_provisioning_in_background(
            "tenant_abc", "a@acme.com", OPERATOR
        )
    )

    assert set_status.call_args.args[2] == CompanyStatus.FAILED


def test_provision_failure_rolls_back_and_marks_failed(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(
        operator_api,
        "provision_tenant",
        AsyncMock(side_effect=HTTPException(status_code=500, detail="boom")),
    )
    rollback = AsyncMock()
    monkeypatch.setattr(operator_api, "rollback_tenant_provisioning", rollback)
    set_status = MagicMock(return_value=_company(CompanyStatus.FAILED))
    monkeypatch.setattr(operator_api, "set_company_status", set_status)

    with pytest.raises(OnyxError) as exc:
        asyncio.run(
            operator_api._provision_and_activate("tenant_abc", "a@acme.com", OPERATOR)
        )

    assert exc.value.error_code is OnyxErrorCode.INTERNAL_ERROR
    rollback.assert_awaited_once()
    assert set_status.call_args.args[2] == CompanyStatus.FAILED


def test_provision_email_failure_keeps_active(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(operator_api, "provision_tenant", AsyncMock())
    monkeypatch.setattr(
        operator_api,
        "send_user_email_invite",
        MagicMock(side_effect=ValueError("email not configured")),
    )
    set_active = MagicMock(
        return_value=_company(
            CompanyStatus.ACTIVE,
            invite_email_status=InviteEmailStatus.NOT_CONFIGURED,
        )
    )
    monkeypatch.setattr(
        operator_api, "set_company_active_with_invite_email", set_active
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=1))

    result = asyncio.run(
        operator_api._provision_and_activate("tenant_abc", "a@acme.com", OPERATOR)
    )
    assert result.status == CompanyStatus.ACTIVE
    assert set_active.call_args.args[2] == InviteEmailStatus.NOT_CONFIGURED


def test_resend_only_for_active(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(
        operator_api,
        "get_company",
        MagicMock(return_value=_company(CompanyStatus.PROVISIONING)),
    )
    with pytest.raises(OnyxError) as exc:
        operator_api.resend_invite("tenant_abc", operator=OPERATOR)
    assert exc.value.error_code is OnyxErrorCode.CONFLICT


def test_resend_not_found(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "get_company", MagicMock(return_value=None))
    with pytest.raises(OnyxError) as exc:
        operator_api.resend_invite("tenant_missing", operator=OPERATOR)
    assert exc.value.error_code is OnyxErrorCode.NOT_FOUND


def test_resend_active_sends_email(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(
        operator_api,
        "get_company",
        MagicMock(return_value=_company(CompanyStatus.ACTIVE)),
    )
    email = MagicMock()
    monkeypatch.setattr(operator_api, "send_user_email_invite", email)
    monkeypatch.setattr(
        operator_api,
        "set_company_invite_email_status",
        MagicMock(
            return_value=_company(
                CompanyStatus.ACTIVE, invite_email_status=InviteEmailStatus.SENT
            )
        ),
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=3))

    result = operator_api.resend_invite("tenant_abc", operator=OPERATOR)
    assert result.seat_count == 3
    email.assert_called_once()


def test_retry_only_for_failed(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(
        operator_api,
        "get_company",
        MagicMock(return_value=_company(CompanyStatus.ACTIVE)),
    )
    bg = BackgroundTasks()
    with pytest.raises(OnyxError) as exc:
        asyncio.run(
            operator_api.retry_company(
                "tenant_abc", background_tasks=bg, operator=OPERATOR
            )
        )
    assert exc.value.error_code is OnyxErrorCode.CONFLICT
    assert len(bg.tasks) == 0


def test_retry_failed_reschedules_provisioning_in_background(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    """Retry has the same H12 risk as invite -- it must also background the
    provision and return the PROVISIONING row fast."""
    monkeypatch.setattr(
        operator_api,
        "get_company",
        MagicMock(return_value=_company(CompanyStatus.FAILED)),
    )
    set_status = MagicMock(return_value=_company(CompanyStatus.PROVISIONING))
    monkeypatch.setattr(operator_api, "set_company_status", set_status)
    core = AsyncMock()
    monkeypatch.setattr(operator_api, "_provision_and_activate", core)

    bg = BackgroundTasks()
    result = asyncio.run(
        operator_api.retry_company("tenant_abc", background_tasks=bg, operator=OPERATOR)
    )

    assert result.status == CompanyStatus.PROVISIONING
    assert set_status.call_args.args[2] == CompanyStatus.PROVISIONING
    core.assert_not_awaited()
    assert len(bg.tasks) == 1


def test_list_attaches_seat_count_only_for_active(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(
        operator_api,
        "list_companies",
        MagicMock(
            return_value=[
                _company(CompanyStatus.ACTIVE, tenant_id="tenant_a"),
                _company(CompanyStatus.PROVISIONING, tenant_id="tenant_b"),
            ]
        ),
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=2))

    result = operator_api.list_companies_endpoint(_=OPERATOR)
    assert len(result) == 2
    assert result[0].seat_count == 2
    assert result[1].seat_count is None


def test_provision_email_sent_sets_status(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(operator_api, "provision_tenant", AsyncMock())
    monkeypatch.setattr(operator_api, "send_user_email_invite", MagicMock())
    set_active = MagicMock(
        return_value=_company(
            CompanyStatus.ACTIVE, invite_email_status=InviteEmailStatus.SENT
        )
    )
    monkeypatch.setattr(
        operator_api, "set_company_active_with_invite_email", set_active
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=1))

    result = asyncio.run(
        operator_api._provision_and_activate("tenant_abc", "a@acme.com", OPERATOR)
    )

    assert result.invite_email_status == InviteEmailStatus.SENT
    assert set_active.call_args.args[2] == InviteEmailStatus.SENT


def test_provision_email_failure_records_failed_keeps_active(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(operator_api, "provision_tenant", AsyncMock())
    monkeypatch.setattr(
        operator_api,
        "send_user_email_invite",
        MagicMock(side_effect=_resend_error("The acme.com domain is not verified")),
    )
    set_active = MagicMock(
        return_value=_company(
            CompanyStatus.ACTIVE,
            invite_email_status=InviteEmailStatus.FAILED,
            invite_email_error="Email address is not verified",
        )
    )
    monkeypatch.setattr(
        operator_api, "set_company_active_with_invite_email", set_active
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=1))

    result = asyncio.run(
        operator_api._provision_and_activate("tenant_abc", "a@acme.com", OPERATOR)
    )

    # tenant goes ACTIVE atomically with the recorded email failure + reason
    assert result.status == CompanyStatus.ACTIVE
    assert set_active.call_args.args[2] == InviteEmailStatus.FAILED
    assert "not verified" in set_active.call_args.args[3]


def test_provision_email_not_configured_skips_send(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", False)
    monkeypatch.setattr(operator_api, "provision_tenant", AsyncMock())
    send = MagicMock()
    monkeypatch.setattr(operator_api, "send_user_email_invite", send)
    set_active = MagicMock(
        return_value=_company(
            CompanyStatus.ACTIVE,
            invite_email_status=InviteEmailStatus.NOT_CONFIGURED,
        )
    )
    monkeypatch.setattr(
        operator_api, "set_company_active_with_invite_email", set_active
    )
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=1))

    result = asyncio.run(
        operator_api._provision_and_activate("tenant_abc", "a@acme.com", OPERATOR)
    )

    send.assert_not_called()
    assert result.invite_email_status == InviteEmailStatus.NOT_CONFIGURED
    assert set_active.call_args.args[2] == InviteEmailStatus.NOT_CONFIGURED


def test_resend_failure_returns_200_with_failed_status(
    monkeypatch: pytest.MonkeyPatch,
    fake_db: MagicMock,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(operator_api, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(
        operator_api,
        "get_company",
        MagicMock(return_value=_company(CompanyStatus.ACTIVE)),
    )
    monkeypatch.setattr(
        operator_api,
        "send_user_email_invite",
        MagicMock(side_effect=_resend_error("The acme.com domain is not verified")),
    )
    set_email = MagicMock(
        return_value=_company(
            CompanyStatus.ACTIVE,
            invite_email_status=InviteEmailStatus.FAILED,
            invite_email_error="Email address is not verified",
        )
    )
    monkeypatch.setattr(operator_api, "set_company_invite_email_status", set_email)
    monkeypatch.setattr(operator_api, "get_tenant_count", MagicMock(return_value=2))

    # no exception: returns 200 with FAILED status in the body
    result = operator_api.resend_invite("tenant_abc", operator=OPERATOR)
    assert result.invite_email_status == InviteEmailStatus.FAILED
    assert result.seat_count == 2


def test_company_enum_columns_server_default_maps_to_enum_name() -> None:
    """Enum(native_enum=False) columns store/read by NAME. A server_default set
    to ``.value`` (lowercase) instead of ``.name`` produces rows that fail to
    map on read and 500 list_companies. Guard both enum columns.
    """
    from onyx.db.models import Company

    enum_cols = {
        "status": CompanyStatus,
        "invite_email_status": InviteEmailStatus,
    }
    for col_name, enum_cls in enum_cols.items():
        col = Company.__table__.c[col_name]
        if col.server_default is None:
            continue
        arg = col.server_default.arg
        default = getattr(arg, "text", arg).strip("'")
        assert default in enum_cls.__members__, (
            f"{col_name} server_default {default!r} is not a valid "
            f"{enum_cls.__name__} NAME; use .name not .value"
        )
