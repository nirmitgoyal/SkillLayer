"""HMAC-signed, replay-defended CSRF state for the GitHub App install redirect.

The GitHub setup redirect carries NO Onyx auth context, so this signed state is
the only tenant+user binding (D-08). Mirrors source_preview_token.py: the secret
is derived from USER_AUTH_SECRET; the token is "<payload_hex>.<hmac_hex>". A jti
is burned in Redis with a TTL so a state cannot be replayed inside its 5-minute
window. Any failure raises OnyxError(CSRF_FAILURE) - never the FastAPI exception
type, never a bare 500. Never log the state or USER_AUTH_SECRET.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from onyx.configs.app_configs import USER_AUTH_SECRET
from onyx.db.engine.sql_engine import is_valid_schema_name
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.redis.tenant_redis_client import TenantRedisClient

# 5-minute window: long enough for the GitHub setup round-trip, short enough to
# bound replay even before the jti burn lands.
_STATE_TTL_SECONDS = 300
_JTI_KEY_PREFIX = "github_install_state_jti:"


def _signing_key() -> bytes:
    return hashlib.sha256(
        f"github-install-state-v1::{USER_AUTH_SECRET}".encode("utf-8")
    ).digest()


def _signature(payload_bytes: bytes) -> str:
    return hmac.new(_signing_key(), payload_bytes, hashlib.sha256).hexdigest()


def mint_github_install_state(*, tenant_id: str, user_id: str) -> str:
    """Return a signed state binding tenant_id + user_id for the install redirect."""
    iat = int(time.time())
    payload: dict[str, str | int] = {
        "tenant": tenant_id,
        "user": user_id,
        "jti": secrets.token_urlsafe(16),
        "iat": iat,
        "exp": iat + _STATE_TTL_SECONDS,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return f"{payload_bytes.hex()}.{_signature(payload_bytes)}"


def verify_github_install_state(
    state: str,
    *,
    redis_client: TenantRedisClient,
) -> dict[str, str | int]:
    """Validate signature (compare_digest, BEFORE expiry), expiry, tenant schema
    name, then burn the jti. Forged / expired / replayed -> OnyxError(CSRF_FAILURE)."""
    parts = state.split(".", 1) if state else []
    if len(parts) != 2:
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")
    payload_hex, provided_sig = parts
    try:
        payload_bytes = bytes.fromhex(payload_hex)
    except ValueError:
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")

    # Signature BEFORE expiry - the claimed exp is trusted only once proven authentic.
    if not hmac.compare_digest(_signature(payload_bytes), provided_sig):
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")

    try:
        raw_payload = json.loads(payload_bytes)
        if not isinstance(raw_payload, dict):
            raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")
        tenant_id = str(raw_payload["tenant"])
        exp = int(raw_payload["exp"])
        jti = str(raw_payload["jti"])
    except (ValueError, KeyError, TypeError):
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")

    if exp < int(time.time()):
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "GitHub install state expired")

    if not is_valid_schema_name(tenant_id):
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")

    # Replay defense: a jti already present means this state was used.
    jti_key = f"{_JTI_KEY_PREFIX}{jti}"
    if redis_client.exists(jti_key):
        raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "GitHub install state replayed")
    redis_client.setex(jti_key, _STATE_TTL_SECONDS, "1")

    payload: dict[str, str | int] = {
        "tenant": tenant_id,
        "user": str(raw_payload.get("user", "")),
        "jti": jti,
        "iat": int(raw_payload.get("iat", 0)),
        "exp": exp,
    }
    return payload
