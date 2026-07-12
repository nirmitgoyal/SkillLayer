from onyx.db.enums import CompanyStatus
from onyx.db.models import Company


def test_company_status_values() -> None:
    assert CompanyStatus.PROVISIONING.value == "provisioning"
    assert CompanyStatus.ACTIVE.value == "active"
    assert CompanyStatus.FAILED.value == "failed"


def test_company_admin_email_is_lowercased() -> None:
    company = Company(
        tenant_id="tenant_abc",
        company_name="Acme",
        admin_email="Admin@Acme.COM",
        created_by="op@hq.com",
    )
    assert company.admin_email == "admin@acme.com"
