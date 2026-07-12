"""GitHub App install + callback routes (Phase 19, T9).

These are gated by ``require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)`` -
DELIBERATELY stricter than the curator-gated trust-packet review routes (D-11):
Connect / repo-config is org-infrastructure, not per-skill review. The GitHub
setup redirect carries NO Onyx auth, so the signed ``state`` is the only
tenant+user binding (D-08). Every modeled failure raises ``OnyxError`` (the
global handler converts it to the canonical ``{"error_code","detail"}`` shape);
a callback NEVER emits a bare 500.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from fastapi import APIRouter
from fastapi import Depends
from pydantic import BaseModel

from onyx.auth.permissions import Permission
from onyx.auth.permissions import require_permission
from onyx.auth.users import current_user
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.github_install import get_github_install
from onyx.db.github_install import upsert_github_install
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.redis.redis_pool import get_redis_client
from onyx.skills.trust_packet.errors import csrf_state_mismatch_error
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.github_install_state import mint_github_install_state
from onyx.skills.trust_packet.github_install_state import verify_github_install_state
from shared_configs.contextvars import get_current_tenant_id

router = APIRouter(prefix="/trust-packet/github")

# The App-install URL is derived from the App slug (``https://github.com/apps/<slug>/installations/new``).
# Plans 02/03 did not introduce a dedicated GITHUB_APP_INSTALL_URL config; the
# slug env var is the source of truth.
_GITHUB_APP_SLUG_ENV = "GITHUB_APP_SLUG"


def _github_app_install_url() -> str:
    """Return the GitHub App install URL derived from ``GITHUB_APP_SLUG``.

    Raises OnyxError(NOT_IMPLEMENTED) if the slug is not configured on this
    worker - never a bare 500. The route handler propagates this so the UI sees
    a typed error instead of an opaque server crash.
    """
    slug = os.environ.get(_GITHUB_APP_SLUG_ENV, "").strip()
    if not slug:
        raise OnyxError(
            OnyxErrorCode.NOT_IMPLEMENTED,
            "GITHUB_APP_SLUG is not configured on this worker.",
        )
    return f"https://github.com/apps/{slug}/installations/new"


class InstallRedirectResponse(BaseModel):
    redirect_url: str


class InstallCallbackResponse(BaseModel):
    # Only success / abandoned are emitted as success bodies; pending-org-approval
    # collapses into TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS per the UI-SPEC outcome map.
    status: str  # "success" | "abandoned"
    account_login: str | None = None
    target_repo: str | None = None


class GitHubConnectStatusResponse(BaseModel):
    connected: bool
    account_login: str | None = None
    target_repo: str | None = None  # "owner/repo" when connected
    # V1 is always None (reconcile-on-use populates reconnect states later;
    # webhooks are V2-deferred). Field exists so the UI banner is wired.
    publish_state: str | None = None


def _github_connect_status() -> GitHubConnectStatusResponse:
    """Resolve the current tenant's connection status (read-only).

    Isolated from the route so unit tests can monkeypatch the DB seam without a
    FastAPI dependency. Never raises for the not-connected case - absence of an
    install row is a normal 'Not connected' state, not an error.
    """
    with get_session_with_current_tenant() as db_session:
        install = get_github_install(db_session)
    if install is None:
        return GitHubConnectStatusResponse(connected=False)
    return GitHubConnectStatusResponse(
        connected=True,
        account_login=install.account_login,
        target_repo=f"{install.target_owner}/{install.target_repo}",
        publish_state=None,
    )


@dataclass(frozen=True)
class InstallResolution:
    account_login: str
    account_type: str
    granted_repos: list[str]
    has_admin_rights: bool


def _resolve_install(installation_id: int) -> InstallResolution:
    """Resolve the granted repos + account for a completed install.

    Wraps ``github_auth.resolve_installation`` (the App-credential I/O lives
    there alongside ``mint_installation_token``). Isolated here so route tests
    can monkeypatch ``install_api._resolve_install`` without a real GitHub call.

    A completed install means GitHub already enforced that the installer had
    admin rights - the no-admin path arrives as ``setup_action == "request"``
    and is handled by the caller before this runs - so ``has_admin_rights`` is
    ``True`` on every resolved install.

    If the App private key is not configured on this worker the resolution
    cannot proceed, so a typed ``OnyxError(NOT_IMPLEMENTED)`` (501) is raised -
    never a bare ``NotImplementedError`` - keeping the callback no-500 contract.
    """
    from onyx.skills.trust_packet.github_auth import GITHUB_APP_PRIVATE_KEY_ENV
    from onyx.skills.trust_packet.github_auth import resolve_installation

    app_pem = os.environ.get(GITHUB_APP_PRIVATE_KEY_ENV, "").strip()
    if not app_pem:
        raise OnyxError(
            OnyxErrorCode.NOT_IMPLEMENTED,
            "GITHUB_APP_PRIVATE_KEY is not configured on this worker.",
        )

    resolution = resolve_installation(app_pem=app_pem, installation_id=installation_id)
    return InstallResolution(
        account_login=resolution.account_login,
        account_type=resolution.account_type,
        granted_repos=resolution.granted_repos,
        has_admin_rights=True,
    )


@router.get("/install")
def github_install(
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
) -> InstallRedirectResponse:
    """Mint a signed state and return the GitHub App install redirect URL.

    FULL_ADMIN-gated (D-11): org-infrastructure, stricter than the curator
    review routes. The state is the only tenant+user binding once GitHub
    redirects the operator off-domain (D-08).
    """
    tenant_id = get_current_tenant_id()
    user_id = str(_.id)
    state = mint_github_install_state(tenant_id=tenant_id, user_id=user_id)
    return InstallRedirectResponse(
        redirect_url=f"{_github_app_install_url()}?state={state}"
    )


@router.get("/status")
def github_connect_status(
    _: User = Depends(current_user),
) -> GitHubConnectStatusResponse:
    """Read-only connection status for the admin panel AND the BASIC /app/skills
    mirror. Authenticated-but-not-admin (D-10): /app/skills shows status text to
    reviewers; the action routes stay FULL_ADMIN (D-11). Exposes no action.
    """
    return _github_connect_status()


@router.get("/callback")
def github_callback(
    state: str,
    # GitHub omits ``code`` on non-OAuth install redirects (only ``installation_id``
    # + ``setup_action``), so it MUST be optional or those callbacks 422 before the
    # handler runs. Unused here; kept for the OAuth callback contract.
    code: str | None = None,  # noqa: ARG001
    installation_id: int | None = None,
    setup_action: str | None = None,
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
) -> InstallCallbackResponse:
    """Verify+burn state, map the 7 UI-SPEC outcomes to named non-500 states,
    upsert the install row on success. ``OnyxError`` throughout - never a bare
    500. FULL_ADMIN-gated (D-11) to match the install route.
    """
    # User abandoned the GitHub setup screen - no install to record.
    if setup_action == "abandoned" or installation_id is None:
        return InstallCallbackResponse(status="abandoned")

    current_tenant_id = get_current_tenant_id()
    redis_client = get_redis_client(tenant_id=current_tenant_id)
    try:
        payload = verify_github_install_state(state, redis_client=redis_client)
    except OnyxError as err:
        if err.error_code == OnyxErrorCode.CSRF_FAILURE:
            # D-09: state-mismatch surfaces CSRF_FAILURE (403) with the
            # trust-packet code embedded in detail, NOT INVALID_INPUT.
            raise csrf_state_mismatch_error()
        raise

    # D-08 anti-CSRF binding: the signed state alone proves authenticity, but the
    # HMAC key is global, so a state minted by an admin in another tenant/session
    # would still verify. Enforce that the state was minted for THIS authenticated
    # tenant + user, else it is a cross-session/cross-tenant CSRF.
    if str(payload["tenant"]) != current_tenant_id or str(payload["user"]) != str(_.id):
        raise csrf_state_mismatch_error()

    # Pending org-owner approval - installer lacked admin rights.
    if setup_action == "request":
        raise onyx_error_for("TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS")

    resolution = _resolve_install(installation_id)
    if not resolution.has_admin_rights:
        raise onyx_error_for("TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS")
    if not resolution.granted_repos:
        raise onyx_error_for("TP_GITHUB_INSTALL_NO_REPOS_GRANTED")

    # ``granted_repos`` are GitHub "owner/repo" full names. The install row stores
    # the BARE repo name (the owner lives in ``target_owner``); a stored
    # "owner/repo" carries a "/" that fails the ``GitHubRepoTarget.repo`` pattern
    # on EVERY read, 400-ing the /trust-packet/skills + /candidates surface. Keep
    # the full slug for the response (its contract IS "owner/repo") but strip the
    # owner prefix before it lands in the row.
    target_slug = resolution.granted_repos[0]
    target_repo = target_slug.rsplit("/", 1)[-1]
    with get_session_with_current_tenant() as db_session:
        # Wrong-org guard: if an install row already exists for this tenant and
        # the new resolution targets a different account, refuse the upsert.
        # "Expected org" is only knowable once a prior install row exists.
        existing = get_github_install(db_session)
        if existing is not None and existing.account_login != resolution.account_login:
            raise onyx_error_for("TP_GITHUB_INSTALL_WRONG_ORG")

        upsert_github_install(
            db_session,
            installation_id=installation_id,
            account_login=resolution.account_login,
            account_type=resolution.account_type,
            target_owner=resolution.account_login,
            target_repo=target_repo,
        )
        db_session.commit()

    return InstallCallbackResponse(
        status="success",
        account_login=resolution.account_login,
        target_repo=target_slug,
    )
