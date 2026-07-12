"""Rate limit for `POST /auth/otp/request`.

Unauthenticated endpoint that triggers an outbound email, so it is a mail-flood
vector. Two buckets are checked in one Redis pipeline: per caller IP and per
requested (lowercased) email. Fails open on Redis errors — losing rate limiting
on a single request beats dropping a legitimate login.

The verify side (`POST /auth/otp/verify`) has its own IP-only limiter here
(`enforce_otp_verify_rate_limit`): an attacker varies the email per request, so
a verify email bucket would add nothing. Same fail-open behavior.
"""

import time

from fastapi import Request

from onyx.configs.app_configs import EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR
from onyx.configs.app_configs import EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR
from onyx.configs.app_configs import EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.utils.client_ip import get_client_ip
from onyx.utils.logger import setup_logger

logger = setup_logger()

_BUCKET_SECONDS = 3600
_REDIS_KEY_PREFIX = "otp_request_rate:"
_VERIFY_REDIS_KEY_PREFIX = "otp_verify_rate:"


def _client_ip(request: Request) -> str:
    return get_client_ip(request) or "unknown"


def _ip_bucket_key(ip: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}ip:{ip}:{bucket}"


def _email_bucket_key(email: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}email:{email}:{bucket}"


async def enforce_otp_request_rate_limit(request: Request, email: str) -> None:
    """Raise ``OnyxError(OTP_RATE_LIMITED)`` if either the IP or email bucket is full.

    Fails open if Redis is unavailable — losing rate-limiting on a single
    request is preferable to dropping a legitimate login.
    """
    ip = _client_ip(request)
    ip_key = _ip_bucket_key(ip)
    email_key = _email_bucket_key(email)

    try:
        redis = await get_async_redis_connection()
        pipe = redis.pipeline()
        pipe.incr(ip_key)
        pipe.expire(ip_key, _BUCKET_SECONDS)
        pipe.incr(email_key)
        pipe.expire(email_key, _BUCKET_SECONDS)
        ip_count_raw, _, email_count_raw, _ = await pipe.execute()
        ip_count = int(ip_count_raw)
        email_count = int(email_count_raw)
    except Exception as e:
        logger.error("OTP request rate-limit Redis error: %s", e)
        return

    if ip_count > EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR:
        logger.warning(
            "OTP request rate limit exceeded for ip=%s count=%s", ip, ip_count
        )
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many code requests from this network. Please wait before trying again.",
        )

    if email_count > EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR:
        logger.warning(
            "OTP request rate limit exceeded for email=%s count=%s",
            email,
            email_count,
        )
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many code requests for this email. Please wait before trying again.",
        )


def _verify_ip_bucket_key(ip: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_VERIFY_REDIS_KEY_PREFIX}ip:{ip}:{bucket}"


async def enforce_otp_verify_rate_limit(request: Request) -> None:
    """Raise ``OnyxError(OTP_RATE_LIMITED)`` if the caller IP has made too many
    verify attempts this hour.

    IP-only: an attacker varies the email per request, so an email bucket would
    add nothing. Fails open if Redis is unavailable — losing rate-limiting on a
    single request beats dropping a legitimate login.
    """
    ip = _client_ip(request)
    ip_key = _verify_ip_bucket_key(ip)

    try:
        redis = await get_async_redis_connection()
        pipe = redis.pipeline()
        pipe.incr(ip_key)
        pipe.expire(ip_key, _BUCKET_SECONDS)
        ip_count_raw, _ = await pipe.execute()
        ip_count = int(ip_count_raw)
    except Exception as e:
        logger.error("OTP verify rate-limit Redis error: %s", e)
        return

    if ip_count > EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR:
        logger.warning(
            "OTP verify rate limit exceeded for ip=%s count=%s", ip, ip_count
        )
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many attempts from this network. Please wait before trying again.",
        )


__all__ = [
    "enforce_otp_request_rate_limit",
    "enforce_otp_verify_rate_limit",
    "_BUCKET_SECONDS",
]
