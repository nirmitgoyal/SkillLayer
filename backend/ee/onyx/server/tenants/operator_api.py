import datetime
from collections.abc import Sequence
from uuid import uuid4

import requests
from fastapi import APIRouter
from fastapi import BackgroundTasks
from fastapi import Depends
from pydantic import BaseModel
from pydantic import EmailStr
from pydantic import field_validator

from ee.onyx.auth.users import current_operator
from ee.onyx.db.company import backfill_legacy_companies
from ee.onyx.db.company import create_company
from ee.onyx.db.company import delete_company
from ee.onyx.db.company import get_company
from ee.onyx.db.company import get_company_by_admin_email
from ee.onyx.db.company import list_companies
from ee.onyx.db.company import set_company_active_with_invite_email
from ee.onyx.db.company import set_company_invite_email_status
from ee.onyx.db.company import set_company_status
from ee.onyx.server.tenants.provisioning import provision_tenant
from ee.onyx.server.tenants.provisioning import rollback_tenant_provisioning
from ee.onyx.server.tenants.user_mapping import get_tenant_count
from ee.onyx.server.tenants.user_mapping import user_owns_a_tenant
from onyx.auth.email_utils import send_user_email_invite
from onyx.configs.app_configs import AUTH_TYPE
from onyx.configs.app_configs import EMAIL_CONFIGURED
from onyx.db.engine.sql_engine import get_session_with_shared_schema
from onyx.db.enums import CompanyStatus
from onyx.db.enums import InviteEmailStatus
from onyx.db.models import Company
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.utils.logger import setup_logger
from shared_configs.configs import TENANT_ID_PREFIX

logger = setup_logger()

router = APIRouter(prefix="/operator")

# A single admin email may own at most one company in these states; FAILED rows
# are excluded so a failed invite can still be retried.
_LIVE_COMPANY_STATUSES = (CompanyStatus.PROVISIONING, CompanyStatus.ACTIVE)


class InviteCompanyRequest(BaseModel):
    company_name: str
    admin_email: EmailStr

    @field_validator("company_name")
    @classmethod
    def _strip_company_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("company_name must not be empty")
        return stripped


class CompanyResponse(BaseModel):
    tenant_id: str
    company_name: str
    admin_email: str
    status: CompanyStatus
    invite_email_status: InviteEmailStatus
    invite_email_error: str | None
    seat_count: int | None
    created_by: str
    created_at: datetime.datetime
    updated_at: datetime.datetime

    @classmethod
    def from_model(cls, company: Company, seat_count: int | None) -> "CompanyResponse":
        return cls(
            tenant_id=company.tenant_id,
            company_name=company.company_name,
            admin_email=company.admin_email,
            status=company.status,
            invite_email_status=company.invite_email_status,
            invite_email_error=company.invite_email_error,
            seat_count=seat_count,
            created_by=company.created_by,
            created_at=company.created_at,
            updated_at=company.updated_at,
        )


def _short_reason(exc: Exception) -> str:
    """Concise human-readable failure reason for the dashboard.

    Resend surfaces the actionable message (e.g. "domain not verified") in the
    HTTP response body, not in str(exc), so prefer the body when present.
    """
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.text[:500]
    return str(exc)[:500]


def _send_invite_and_classify(
    admin_email: str, operator: User
) -> tuple[InviteEmailStatus, str | None]:
    """Attempt the invite email; classify the outcome. Never raises."""
    if not EMAIL_CONFIGURED:
        return InviteEmailStatus.NOT_CONFIGURED, None
    try:
        send_user_email_invite(admin_email, operator, AUTH_TYPE)
        return InviteEmailStatus.SENT, None
    except ValueError:
        # send_email raises ValueError("Email is not configured.")
        return InviteEmailStatus.NOT_CONFIGURED, None
    except Exception as e:
        logger.exception("Invite email send failed for %s", admin_email)
        return InviteEmailStatus.FAILED, _short_reason(e)


def _mark_company_failed_quietly(tenant_id: str) -> None:
    """Best-effort transition to FAILED; never raises.

    The persisted FAILED row is what the operator retries, so we must not let a
    secondary error (rollback, DB blip) leave the row stuck in PROVISIONING.
    """
    try:
        with get_session_with_shared_schema() as db_session:
            set_company_status(db_session, tenant_id, CompanyStatus.FAILED)
    except Exception:
        logger.exception(
            "Failed to mark tenant %s FAILED; row may remain PROVISIONING.",
            tenant_id,
        )


async def _run_provisioning_in_background(
    tenant_id: str, admin_email: str, operator: User
) -> None:
    """Background entrypoint for the ~50s provision so the HTTP request can
    return immediately (Heroku H12s any request without a response in 30s).

    ``_provision_and_activate`` already rolls back + marks FAILED and re-raises
    on a provisioning error -- but off the request path nothing catches that
    re-raise (or a failure in the later activate/email step). Catch everything
    here and guarantee the row lands FAILED so ``retry_company`` can recover it.
    """
    try:
        await _provision_and_activate(tenant_id, admin_email, operator)
    except Exception:
        logger.exception("Background provisioning failed for tenant %s.", tenant_id)
        _mark_company_failed_quietly(tenant_id)


async def _provision_and_activate(
    tenant_id: str, admin_email: str, operator: User
) -> CompanyResponse:
    """Shared provision core used by invite and retry.

    On any provisioning failure: roll back the tenant, mark the row FAILED,
    and re-raise as a canonical OnyxError. (`provision_tenant` raises
    fastapi.HTTPException, not OnyxError, so we catch broadly here.) The
    persisted FAILED row is what the operator retries.
    On success: classify the invite-email send (SENT/FAILED/NOT_CONFIGURED),
    persist it on the company, mark ACTIVE. Email failure keeps the row ACTIVE
    -- the tenant is healthy; the dashboard shows the failure and the operator
    can Resend.
    Uses short-lived shared-schema sessions so no DB connection is held across
    the long `provision_tenant` await (which runs migrations + Vespa setup).
    """
    try:
        await provision_tenant(tenant_id, admin_email)
    except Exception as e:
        logger.exception(
            "Provisioning failed for tenant %s; rolling back and marking FAILED.",
            tenant_id,
        )
        try:
            await rollback_tenant_provisioning(tenant_id)
        except Exception:
            logger.exception("Rollback also failed for tenant %s.", tenant_id)
        _mark_company_failed_quietly(tenant_id)
        if isinstance(e, OnyxError):
            raise
        raise OnyxError(
            OnyxErrorCode.INTERNAL_ERROR, "Failed to provision the tenant."
        ) from e

    email_status, email_error = _send_invite_and_classify(admin_email, operator)

    with get_session_with_shared_schema() as db_session:
        company = set_company_active_with_invite_email(
            db_session, tenant_id, email_status, email_error
        )
    return CompanyResponse.from_model(company, get_tenant_count(tenant_id))


@router.get("/companies")
def list_companies_endpoint(
    _: User = Depends(current_operator),
) -> list[CompanyResponse]:
    with get_session_with_shared_schema() as db_session:
        # Surface tenants provisioned directly (not via the invite flow) by
        # creating Company rows for them on read. Idempotent.
        backfill_legacy_companies(db_session)
        companies: Sequence[Company] = list_companies(db_session)
        return [
            CompanyResponse.from_model(
                company,
                get_tenant_count(company.tenant_id)
                if company.status == CompanyStatus.ACTIVE
                else None,
            )
            for company in companies
        ]


@router.post("/companies/invite", status_code=202)
async def invite_company(
    req: InviteCompanyRequest,
    background_tasks: BackgroundTasks,
    operator: User = Depends(current_operator),
) -> CompanyResponse:
    """Create the company row and return it immediately as PROVISIONING; the
    ~50s provision runs in the background. The operator UI polls ``/companies``
    until the row flips ACTIVE/FAILED. Returning inline would blow the 30s
    Heroku router timeout (H12) on every invite.
    """
    admin_email = req.admin_email.lower()
    if user_owns_a_tenant(admin_email):
        raise OnyxError(
            OnyxErrorCode.CONFLICT,
            "That admin email already belongs to a company.",
        )

    tenant_id = f"{TENANT_ID_PREFIX}{uuid4()}"
    with get_session_with_shared_schema() as db_session:
        # Dedup against the company row itself, in the same transaction that
        # creates it. ``user_owns_a_tenant`` reads the user-tenant mapping,
        # which isn't written until provisioning finishes -- so a timeout-retry
        # would otherwise slip past it and create a duplicate company. The
        # company row is committed synchronously here, before we return, so the
        # retry sees it.
        if (
            get_company_by_admin_email(
                db_session, admin_email, statuses=_LIVE_COMPANY_STATUSES
            )
            is not None
        ):
            raise OnyxError(
                OnyxErrorCode.CONFLICT,
                "That admin email already belongs to a company.",
            )
        company = create_company(
            db_session,
            tenant_id=tenant_id,
            company_name=req.company_name,
            admin_email=admin_email,
            created_by=operator.email,
        )
        response = CompanyResponse.from_model(company, None)

    background_tasks.add_task(
        _run_provisioning_in_background, tenant_id, admin_email, operator
    )
    return response


@router.post("/companies/{tenant_id}/resend-invite")
def resend_invite(
    tenant_id: str,
    operator: User = Depends(current_operator),
) -> CompanyResponse:
    with get_session_with_shared_schema() as db_session:
        company = get_company(db_session, tenant_id)
        if company is None:
            raise OnyxError(OnyxErrorCode.NOT_FOUND, "Company not found.")
        if company.status != CompanyStatus.ACTIVE:
            raise OnyxError(
                OnyxErrorCode.CONFLICT,
                "Can only resend invites for active companies.",
            )
        email_status, email_error = _send_invite_and_classify(
            company.admin_email, operator
        )
        company = set_company_invite_email_status(
            db_session, tenant_id, email_status, email_error
        )
        return CompanyResponse.from_model(company, get_tenant_count(tenant_id))


@router.delete("/companies/{tenant_id}", status_code=204)
async def delete_company_endpoint(
    tenant_id: str,
    _: User = Depends(current_operator),
) -> None:
    """Tear down a company: drop its tenant data (schema + user mappings) and
    delete the operator-facing company row.

    Teardown reuses ``rollback_tenant_provisioning`` (best-effort, never raises),
    so the company row is always removed afterwards and disappears from the list.
    Teardown is a fast DROP, so this runs inline -- no H12 risk like provisioning.

    ponytail: allowed in any status; deleting mid-PROVISIONING races the
    background provision, but rollback is idempotent and the row is gone either
    way -- acceptable for an operator-only destructive action.
    """
    with get_session_with_shared_schema() as db_session:
        if get_company(db_session, tenant_id) is None:
            raise OnyxError(OnyxErrorCode.NOT_FOUND, "Company not found.")

    await rollback_tenant_provisioning(tenant_id)

    with get_session_with_shared_schema() as db_session:
        delete_company(db_session, tenant_id)


@router.post("/companies/{tenant_id}/retry", status_code=202)
async def retry_company(
    tenant_id: str,
    background_tasks: BackgroundTasks,
    operator: User = Depends(current_operator),
) -> CompanyResponse:
    """Re-run provisioning for a FAILED company. Like invite, the ~50s provision
    runs in the background and the PROVISIONING row is returned immediately to
    avoid the 30s H12 timeout.
    """
    with get_session_with_shared_schema() as db_session:
        company = get_company(db_session, tenant_id)
        if company is None:
            raise OnyxError(OnyxErrorCode.NOT_FOUND, "Company not found.")
        if company.status != CompanyStatus.FAILED:
            raise OnyxError(
                OnyxErrorCode.CONFLICT,
                "Can only retry companies that have failed.",
            )
        admin_email = company.admin_email
        company = set_company_status(db_session, tenant_id, CompanyStatus.PROVISIONING)
        response = CompanyResponse.from_model(company, None)

    background_tasks.add_task(
        _run_provisioning_in_background, tenant_id, admin_email, operator
    )
    return response
