"""Signed-token minting/verification for source-preview popovers (Phase 15).

Pure HMAC logic — no DB, no I/O. Mirrors the captcha-cookie pattern
(``onyx.auth.captcha``): the secret is derived from ``USER_AUTH_SECRET`` and
the token is ``"<expiry_epoch>.<hex_hmac>"``. The signed payload binds the
token to ``tenant_id + candidate_id + evidence_ref`` so a token minted for one
scope cannot be replayed against another — verification recomputes the
signature from the *request-supplied* scope, so any mismatch fails closed.

The token alone is NOT authentication: the route still requires an
authenticated SSO session (``current_curator_or_admin_user``).
"""

from __future__ import annotations

import datetime
import hashlib
import hmac

from pydantic import BaseModel
from pydantic import ConfigDict

from onyx.configs.app_configs import USER_AUTH_SECRET
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

# 24h TTL (Done #1). A reviewer who leaves the screen open longer re-mints via
# the "Refresh link" action rather than holding a long-lived capability.
SOURCE_PREVIEW_TOKEN_TTL_SECONDS = 24 * 60 * 60

# US (unit separator) cannot appear in tenant ids / UUIDs / Slack document ids,
# so it is an unambiguous field delimiter for the signed payload.
_FIELD_SEP = "\x1f"


class MintedSourcePreviewToken(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    token: str
    expires_at: datetime.datetime


def _signing_key() -> bytes:
    return hashlib.sha256(
        f"onyx-source-preview-token-v1::{USER_AUTH_SECRET}".encode("utf-8")
    ).digest()


def _signature(
    *,
    tenant_id: str,
    candidate_id: str,
    evidence_ref: str,
    expiry: int,
) -> str:
    payload = _FIELD_SEP.join((tenant_id, candidate_id, evidence_ref, str(expiry)))
    return hmac.new(_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def mint_source_preview_token(
    *,
    tenant_id: str,
    candidate_id: str,
    evidence_ref: str,
    now: datetime.datetime,
) -> MintedSourcePreviewToken:
    expiry = int(now.timestamp()) + SOURCE_PREVIEW_TOKEN_TTL_SECONDS
    sig = _signature(
        tenant_id=tenant_id,
        candidate_id=candidate_id,
        evidence_ref=evidence_ref,
        expiry=expiry,
    )
    return MintedSourcePreviewToken(
        token=f"{expiry}.{sig}",
        expires_at=datetime.datetime.fromtimestamp(expiry, tz=datetime.timezone.utc),
    )


def verify_source_preview_token(
    token: str,
    *,
    tenant_id: str,
    candidate_id: str,
    evidence_ref: str,
    now: datetime.datetime,
) -> None:
    """Raise ``OnyxError`` and serve NO evidence on any of: malformed token,
    forged/out-of-scope signature (403 ``UNAUTHORIZED``), or an authentic but
    expired token (401 ``TOKEN_EXPIRED``). Signature is checked before expiry so
    the claimed expiry value is trusted only once it is proven authentic."""
    parts = token.split(".", 1) if token else []
    if len(parts) != 2:
        raise OnyxError(OnyxErrorCode.UNAUTHORIZED, "Invalid source-preview token")
    expiry_str, provided_sig = parts
    try:
        expiry = int(expiry_str)
    except ValueError:
        raise OnyxError(OnyxErrorCode.UNAUTHORIZED, "Invalid source-preview token")

    expected_sig = _signature(
        tenant_id=tenant_id,
        candidate_id=candidate_id,
        evidence_ref=evidence_ref,
        expiry=expiry,
    )
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise OnyxError(OnyxErrorCode.UNAUTHORIZED, "Invalid source-preview token")

    if expiry < int(now.timestamp()):
        raise OnyxError(OnyxErrorCode.TOKEN_EXPIRED, "Source-preview link expired")
