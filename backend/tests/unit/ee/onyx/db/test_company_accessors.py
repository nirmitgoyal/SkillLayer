from unittest.mock import MagicMock

from ee.onyx.db.company import create_company
from ee.onyx.db.company import set_company_status
from onyx.db.enums import CompanyStatus
from onyx.db.models import Company


def test_create_company_builds_provisioning_row_with_lowercased_email() -> None:
    db = MagicMock()
    company = create_company(
        db,
        tenant_id="tenant_abc",
        company_name="Acme",
        admin_email="Admin@Acme.COM",
        created_by="op@hq.com",
    )
    assert isinstance(company, Company)
    assert company.status == CompanyStatus.PROVISIONING
    assert company.admin_email == "admin@acme.com"
    db.add.assert_called_once_with(company)
    db.commit.assert_called_once()


def test_set_company_status_updates_and_commits() -> None:
    db = MagicMock()
    existing = Company(
        tenant_id="tenant_abc",
        company_name="Acme",
        admin_email="admin@acme.com",
        created_by="op@hq.com",
    )
    db.scalars.return_value.first.return_value = existing

    result = set_company_status(db, "tenant_abc", CompanyStatus.ACTIVE)

    assert result.status == CompanyStatus.ACTIVE
    db.commit.assert_called_once()
