from collections.abc import Sequence

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from onyx.db.enums import CompanyStatus
from onyx.db.enums import InviteEmailStatus
from onyx.db.models import Company
from onyx.db.models import UserTenantMapping
from shared_configs.configs import POSTGRES_DEFAULT_SCHEMA
from shared_configs.configs import TENANT_ID_PREFIX


def create_company(
    db_session: Session,
    *,
    tenant_id: str,
    company_name: str,
    admin_email: str,
    created_by: str,
) -> Company:
    company = Company(
        tenant_id=tenant_id,
        company_name=company_name,
        admin_email=admin_email,
        status=CompanyStatus.PROVISIONING,
        created_by=created_by,
    )
    db_session.add(company)
    db_session.commit()
    db_session.refresh(company)
    return company


def get_company(db_session: Session, tenant_id: str) -> Company | None:
    return db_session.scalars(
        select(Company).where(Company.tenant_id == tenant_id)
    ).first()


def get_company_by_admin_email(
    db_session: Session,
    admin_email: str,
    statuses: Sequence[CompanyStatus] | None = None,
) -> Company | None:
    """First company owned by ``admin_email``, optionally scoped to ``statuses``.

    Used as a dedupe guard: a single admin email may have at most one
    PROVISIONING/ACTIVE company. FAILED rows are excluded by the caller so a
    legitimate retry of a failed invite is still allowed.
    """
    stmt = select(Company).where(Company.admin_email == admin_email)
    if statuses is not None:
        stmt = stmt.where(Company.status.in_(statuses))
    return db_session.scalars(stmt).first()


def backfill_legacy_companies(db_session: Session) -> None:
    """Create Company rows for tenants that were provisioned directly (e.g. the
    HQ tenant) rather than through the operator invite flow, so they show on the
    dashboard.

    A "legacy" tenant is one that has an active ``UserTenantMapping`` but no
    ``Company`` row. We derive ``admin_email`` (and, for lack of anything
    better, ``company_name``) from the earliest active mapping email, mark it
    ACTIVE (the schema exists and has users), and record it as backfilled.

    Idempotent and safe to run on every dashboard load: ``tenant_id`` is the
    primary key, so concurrent operator loads collapse via ON CONFLICT DO
    NOTHING, and the pre-filter means steady state issues no writes.
    """
    existing: set[str] = set(db_session.scalars(select(Company.tenant_id)).all())

    # Earliest (deterministic) admin email per real tenant from active mappings.
    rows = db_session.execute(
        select(UserTenantMapping.tenant_id, func.min(UserTenantMapping.email))
        .where(
            UserTenantMapping.active == True,  # noqa: E712
            UserTenantMapping.tenant_id != POSTGRES_DEFAULT_SCHEMA,
            UserTenantMapping.tenant_id.like(f"{TENANT_ID_PREFIX}%"),
        )
        .group_by(UserTenantMapping.tenant_id)
    ).all()

    to_insert = [
        {
            "tenant_id": tenant_id,
            "company_name": admin_email,
            "admin_email": admin_email,
            "status": CompanyStatus.ACTIVE,
            "invite_email_status": InviteEmailStatus.NOT_CONFIGURED,
            "created_by": "legacy-backfill",
        }
        for tenant_id, admin_email in rows
        if tenant_id not in existing
    ]
    if not to_insert:
        return

    db_session.execute(
        pg_insert(Company)
        .values(to_insert)
        .on_conflict_do_nothing(index_elements=["tenant_id"])
    )
    db_session.commit()


def list_companies(db_session: Session) -> Sequence[Company]:
    return db_session.scalars(select(Company).order_by(Company.created_at.desc())).all()


def delete_company(db_session: Session, tenant_id: str) -> bool:
    """Delete the company row. Returns False if it didn't exist.

    Tenant data/metadata teardown (schema, user mappings) is the caller's job
    via ``rollback_tenant_provisioning``; this only drops the operator-facing
    company record.
    """
    company = get_company(db_session, tenant_id)
    if company is None:
        return False
    db_session.delete(company)
    db_session.commit()
    return True


def set_company_status(
    db_session: Session, tenant_id: str, status: CompanyStatus
) -> Company:
    company = get_company(db_session, tenant_id)
    if company is None:
        raise ValueError(f"Company not found for tenant_id={tenant_id}")
    company.status = status
    db_session.commit()
    db_session.refresh(company)
    return company


def set_company_invite_email_status(
    db_session: Session,
    tenant_id: str,
    invite_email_status: InviteEmailStatus,
    invite_email_error: str | None = None,
) -> Company:
    company = get_company(db_session, tenant_id)
    if company is None:
        raise ValueError(f"Company not found for tenant_id={tenant_id}")
    company.invite_email_status = invite_email_status
    company.invite_email_error = invite_email_error
    db_session.commit()
    db_session.refresh(company)
    return company


def set_company_active_with_invite_email(
    db_session: Session,
    tenant_id: str,
    invite_email_status: InviteEmailStatus,
    invite_email_error: str | None = None,
) -> Company:
    """Mark the company ACTIVE and record the invite-email outcome in one commit.

    The activation path used to write status and the invite-email fields in two
    separate commits; a crash between them left the row ACTIVE with a stale
    `pending` invite-email status (and churned `updated_at` twice). Folding both
    into a single transaction makes the activation atomic. `set_company_status`
    and `set_company_invite_email_status` stay for the FAILED/PROVISIONING and
    resend paths, which each touch only one of these fields.
    """
    company = get_company(db_session, tenant_id)
    if company is None:
        raise ValueError(f"Company not found for tenant_id={tenant_id}")
    company.status = CompanyStatus.ACTIVE
    company.invite_email_status = invite_email_status
    company.invite_email_error = invite_email_error
    db_session.commit()
    db_session.refresh(company)
    return company
