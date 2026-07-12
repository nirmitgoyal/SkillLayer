"""Redis-backed store for email login one-time-passcodes.

Stores only the SHA-256 hash of the code (never the code itself), with a TTL,
single-use semantics, and a per-code attempt cap. Login is pre-tenant, so keys
live in the shared/global Redis namespace (same as the signup rate limiter).
"""

import hashlib
import secrets
from enum import Enum

from onyx.configs.app_configs import DEV_MODE
from onyx.configs.app_configs import EMAIL_OTP_CODE_TTL_SECONDS
from onyx.configs.app_configs import EMAIL_OTP_MAX_ATTEMPTS
from onyx.configs.app_configs import EMAIL_OTP_TEST_SEAM_ENABLED
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.utils.logger import setup_logger

logger = setup_logger()

_CODE_KEY_PREFIX = "otp_login:code:"
_ATTEMPTS_KEY_PREFIX = "otp_login:attempts:"
_TEST_CODE_KEY_PREFIX = "otp_login:test_code:"
_CODE_DIGITS = 6


class OtpVerifyResult(str, Enum):
    OK = "ok"
    INVALID = "invalid"
    EXPIRED = "expired"
    TOO_MANY_ATTEMPTS = "too_many_attempts"


def _code_key(email: str) -> str:
    return f"{_CODE_KEY_PREFIX}{email}"


def _attempts_key(email: str) -> str:
    return f"{_ATTEMPTS_KEY_PREFIX}{email}"


def _otp_test_seam_enabled() -> bool:
    # Double gated: DEV_MODE is never set in production, and the explicit flag
    # must also be on. Either being off disables plaintext capture entirely.
    return DEV_MODE and EMAIL_OTP_TEST_SEAM_ENABLED


def _test_code_key(email: str) -> str:
    return f"{_TEST_CODE_KEY_PREFIX}{email}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _generate_code() -> str:
    return f"{secrets.randbelow(10**_CODE_DIGITS):0{_CODE_DIGITS}d}"


async def issue_code(email: str) -> str:
    """Generate a fresh code, store its hash with a TTL, reset attempts.

    Returns the plaintext code so the caller can email it. The plaintext is
    never persisted.
    """
    code = _generate_code()
    redis = await get_async_redis_connection()
    await redis.set(_code_key(email), _hash_code(code), ex=EMAIL_OTP_CODE_TTL_SECONDS)
    await redis.delete(_attempts_key(email))
    if _otp_test_seam_enabled():
        await redis.set(_test_code_key(email), code, ex=EMAIL_OTP_CODE_TTL_SECONDS)
    return code


async def verify_code(email: str, submitted_code: str) -> OtpVerifyResult:
    """Check a submitted code. Consumes the code on success or attempt-cap."""
    redis = await get_async_redis_connection()
    stored = await redis.get(_code_key(email))
    if stored is None:
        return OtpVerifyResult.EXPIRED

    stored_hash = stored.decode("utf-8") if isinstance(stored, bytes) else str(stored)

    attempts = int(await redis.incr(_attempts_key(email)))
    await redis.expire(_attempts_key(email), EMAIL_OTP_CODE_TTL_SECONDS)
    if attempts >= EMAIL_OTP_MAX_ATTEMPTS:
        await redis.delete(_code_key(email))
        await redis.delete(_attempts_key(email))
        return OtpVerifyResult.TOO_MANY_ATTEMPTS

    if secrets.compare_digest(stored_hash, _hash_code(submitted_code)):
        await redis.delete(_code_key(email))
        await redis.delete(_attempts_key(email))
        return OtpVerifyResult.OK

    return OtpVerifyResult.INVALID


async def read_test_code(email: str) -> str | None:
    """Return the stashed plaintext OTP for E2E, or None. Gated + never in prod."""
    if not _otp_test_seam_enabled():
        return None
    redis = await get_async_redis_connection()
    stored = await redis.get(_test_code_key(email))
    if stored is None:
        return None
    return stored.decode("utf-8") if isinstance(stored, bytes) else str(stored)
