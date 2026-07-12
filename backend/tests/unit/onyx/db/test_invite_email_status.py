from unittest.mock import MagicMock

import pytest

from ee.onyx.db import company as company_db
from onyx.db.enums import CompanyStatus
from onyx.db.enums import InviteEmailStatus
from onyx.db.models import Company


def test_invite_email_status_values() -> None:
    assert InviteEmailStatus.PENDING.value == "pending"
    assert InviteEmailStatus.SENT.value == "sent"
    assert InviteEmailStatus.FAILED.value == "failed"
    assert InviteEmailStatus.NOT_CONFIGURED.value == "not_configured"


def test_company_has_invite_email_columns() -> None:
    cols = Company.__table__.columns
    assert "invite_email_status" in cols
    assert "invite_email_error" in cols
    assert cols["invite_email_status"].nullable is False
    assert cols["invite_email_error"].nullable is True


def test_set_company_invite_email_status_updates_fields() -> None:
    fake_company = MagicMock()
    db = MagicMock()
    company_db.get_company = MagicMock(return_value=fake_company)  # type: ignore[assignment]

    result = company_db.set_company_invite_email_status(
        db, "tenant_abc", InviteEmailStatus.FAILED, "554 not verified"
    )

    assert fake_company.invite_email_status == InviteEmailStatus.FAILED
    assert fake_company.invite_email_error == "554 not verified"
    db.commit.assert_called_once()
    assert result is fake_company


def test_set_company_invite_email_status_missing_raises() -> None:
    db = MagicMock()
    company_db.get_company = MagicMock(return_value=None)  # type: ignore[assignment]
    with pytest.raises(ValueError):
        company_db.set_company_invite_email_status(
            db, "tenant_missing", InviteEmailStatus.SENT
        )


def test_set_company_active_with_invite_email_sets_all_fields_one_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Folds ACTIVE + invite-email fields into a single commit so a crash can't
    # leave the row ACTIVE with a stale `pending` invite-email status.
    fake_company = MagicMock()
    db = MagicMock()
    monkeypatch.setattr(company_db, "get_company", MagicMock(return_value=fake_company))

    result = company_db.set_company_active_with_invite_email(
        db, "tenant_abc", InviteEmailStatus.FAILED, "554 not verified"
    )

    assert fake_company.status == CompanyStatus.ACTIVE
    assert fake_company.invite_email_status == InviteEmailStatus.FAILED
    assert fake_company.invite_email_error == "554 not verified"
    db.commit.assert_called_once()
    assert result is fake_company


def test_set_company_active_with_invite_email_missing_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    monkeypatch.setattr(company_db, "get_company", MagicMock(return_value=None))
    with pytest.raises(ValueError):
        company_db.set_company_active_with_invite_email(
            db, "tenant_missing", InviteEmailStatus.SENT
        )
