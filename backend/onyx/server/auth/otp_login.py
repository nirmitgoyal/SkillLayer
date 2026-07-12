"""Passwordless email one-time-passcode login for existing/invited users.

`POST /auth/otp/request` issues a code to eligible emails (existing or invited)
and emails it; the response is intentionally identical whether or not a code was
sent, to avoid leaking membership. `POST /auth/otp/verify` checks the code and,
on success, establishes the normal session cookie. Neither endpoint provisions a
tenant or widens invite-only.
"""

from fastapi import APIRouter
from fastapi import Query
from fastapi import Request
from fastapi import Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pydantic import Field

from onyx.auth.captcha import CaptchaAction
from onyx.auth.captcha import verify_captcha_token
from onyx.auth.email_utils import send_login_code_email
from onyx.auth.otp_rate_limit import enforce_otp_request_rate_limit
from onyx.auth.otp_rate_limit import enforce_otp_verify_rate_limit
from onyx.auth.otp_store import issue_code
from onyx.auth.otp_store import OtpVerifyResult
from onyx.auth.otp_store import read_test_code
from onyx.auth.otp_store import verify_code
from onyx.auth.users import get_or_create_user_and_login_via_otp
from onyx.auth.users import resolve_eligible_tenant_for_otp
from onyx.configs.app_configs import CAPTCHA_ENABLED
from onyx.configs.app_configs import EMAIL_CONFIGURED
from onyx.configs.constants import PUBLIC_API_TAGS
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.utils.logger import setup_logger

logger = setup_logger()

router = APIRouter(prefix="/auth", tags=PUBLIC_API_TAGS)

_MAX_EMAIL_CHARS = 320  # RFC 3696 §3 upper bound
_CODE_LEN = 6


class OtpRequestBody(BaseModel):
    email: str = Field(..., max_length=_MAX_EMAIL_CHARS)


class OtpRequestResponse(BaseModel):
    status: str = "ok"


class OtpVerifyBody(BaseModel):
    email: str = Field(..., max_length=_MAX_EMAIL_CHARS)
    code: str = Field(..., min_length=_CODE_LEN, max_length=_CODE_LEN)


def _normalize(email: str) -> str:
    return email.strip().lower()


@router.post("/otp/request")
async def otp_request(body: OtpRequestBody, request: Request) -> OtpRequestResponse:
    email = _normalize(body.email)

    if CAPTCHA_ENABLED:
        token = request.headers.get("X-Captcha-Token", "")
        await verify_captcha_token(token, CaptchaAction.LOGIN)

    await enforce_otp_request_rate_limit(request, email)

    # From here every path returns the same generic 200 (anti-enumeration).
    if not EMAIL_CONFIGURED:
        logger.error("OTP request but email is not configured; skipping %s", email)
        return OtpRequestResponse()

    tenant_id = await resolve_eligible_tenant_for_otp(email)
    if tenant_id is None:
        logger.info("OTP request for ineligible email; no code sent")
        return OtpRequestResponse()

    try:
        code = await issue_code(email)
        send_login_code_email(email, code)
    except Exception:
        # Swallow so callers can't enumerate mail-infra/eligibility state.
        logger.exception("Failed to issue/send OTP login code")

    return OtpRequestResponse()


@router.post("/otp/verify")
async def otp_verify(body: OtpVerifyBody, request: Request) -> Response:
    email = _normalize(body.email)

    # Per-IP throttle so one IP can't brute-force across many emails. Captcha is
    # still intentionally OFF here (unlike otp_request): success requires
    # possession of a code emailed only to the eligible address, and
    # verify_code's per-code attempt cap bounds guessing against a single code.
    await enforce_otp_verify_rate_limit(request)

    result = await verify_code(email, body.code)
    if result is OtpVerifyResult.TOO_MANY_ATTEMPTS:
        raise OnyxError(
            OnyxErrorCode.OTP_TOO_MANY_ATTEMPTS,
            "Too many incorrect attempts. Please request a new code.",
        )
    if result is not OtpVerifyResult.OK:
        raise OnyxError(
            OnyxErrorCode.OTP_INVALID_OR_EXPIRED,
            "That code is invalid or has expired. Please request a new one.",
        )

    return await get_or_create_user_and_login_via_otp(email, request)


@router.get("/otp/test/last-code")
async def otp_test_last_code(
    email: str = Query(..., max_length=_MAX_EMAIL_CHARS),
) -> Response:
    # Test-only seam. read_test_code returns None unless DEV_MODE and
    # EMAIL_OTP_TEST_SEAM_ENABLED are both set, so this is a plain 404 in prod.
    code = await read_test_code(_normalize(email))
    if code is None:
        return Response(status_code=404)
    return JSONResponse({"code": code})
