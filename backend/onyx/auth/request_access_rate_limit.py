"""Rate limit for the public `POST /auth/request-access` endpoint.

Mirrors ``signup_rate_limit`` but with two differences:

* The endpoint is always rate-limited, regardless of ``MULTI_TENANT``. It is
  unauthenticated and triggers an outbound email, so it is the cheapest mail-
  flood vector on the API surface.
* Two buckets are checked in a single Redis pipeline — one keyed by the
  caller's IP, one keyed by the (lowercased) requested email. The per-email
  bucket prevents a single rotating-IP attacker from spamming the admin with
  the same address; the per-IP bucket prevents a single address from
  registering many distinct emails from one machine.
"""

import time

from fastapi import Request

from onyx.configs.app_configs import REQUEST_ACCESS_PER_IP_PER_HOUR
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.utils.client_ip import get_client_ip
from onyx.utils.logger import setup_logger

logger = setup_logger()

_BUCKET_SECONDS = 3600
_PER_EMAIL_PER_HOUR = 1
_REDIS_KEY_PREFIX = "request_access_rate:"


def _client_ip(request: Request) -> str:
    return get_client_ip(request) or "unknown"


def _ip_bucket_key(ip: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}ip:{ip}:{bucket}"


def _email_bucket_key(email: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}email:{email}:{bucket}"


async def enforce_request_access_rate_limit(request: Request, email: str) -> None:
    """Raise ``OnyxError(RATE_LIMITED)`` if either the IP or email bucket is full.

    Fails open if Redis is unavailable — losing rate-limiting on a single
    request is preferable to dropping a legitimate access request.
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
        logger.error("Request-access rate-limit Redis error: %s", e)
        return

    if ip_count > REQUEST_ACCESS_PER_IP_PER_HOUR:
        logger.warning(
            "Request-access rate limit exceeded for ip=%s count=%s", ip, ip_count
        )
        raise OnyxError(
            OnyxErrorCode.RATE_LIMITED,
            "Too many access requests from this network. Please wait before trying again.",
        )

    if email_count > _PER_EMAIL_PER_HOUR:
        logger.warning(
            "Request-access rate limit exceeded for email=%s count=%s",
            email,
            email_count,
        )
        raise OnyxError(
            OnyxErrorCode.RATE_LIMITED,
            "An access request for this email was already received. Please wait before trying again.",
        )


__all__ = [
    "enforce_request_access_rate_limit",
    "_BUCKET_SECONDS",
    "_PER_EMAIL_PER_HOUR",
]
