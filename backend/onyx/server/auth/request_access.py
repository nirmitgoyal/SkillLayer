"""Public endpoint that lets a rejected signup ask an operator for access.

The signup flows in ``UserManager.create`` and ``UserManager.oauth_callback``
reject anyone whose email is not invited or whose tenant is not provisioned
with ``OnyxErrorCode.EMAIL_NOT_ON_ALLOWLIST``. The frontend signup page surfaces
that as a Request Access button; the button POSTs here.

This endpoint validates the address, applies per-IP and per-email rate
limits, and emails ``REQUEST_ACCESS_ADMIN_EMAIL`` via the existing
``send_email`` helper. After rate-limit and format checks succeed it always
responds 200 — the response is intentionally identical whether the email
was already invited, whether mail delivery succeeded, or whether
email is configured at all. That avoids leaking invite membership and
delivery health to an unauthenticated caller.
"""

from datetime import datetime
from datetime import timezone
from html import escape

from email_validator import EmailNotValidError
from email_validator import validate_email
from fastapi import APIRouter
from fastapi import Request
from pydantic import BaseModel
from pydantic import Field

from onyx.auth.email_utils import build_html_email
from onyx.auth.email_utils import send_email
from onyx.auth.request_access_rate_limit import enforce_request_access_rate_limit
from onyx.configs.app_configs import EMAIL_CONFIGURED
from onyx.configs.app_configs import EMAIL_FROM
from onyx.configs.app_configs import REQUEST_ACCESS_ADMIN_EMAIL
from onyx.configs.constants import ONYX_DEFAULT_APPLICATION_NAME
from onyx.configs.constants import PUBLIC_API_TAGS
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.runtime.onyx_runtime import OnyxRuntime
from onyx.utils.logger import setup_logger

logger = setup_logger()

router = APIRouter(prefix="/auth", tags=PUBLIC_API_TAGS)

_MAX_MESSAGE_CHARS = 1000
_MAX_EMAIL_CHARS = 320  # RFC 3696 §3 upper bound


class RequestAccessBody(BaseModel):
    email: str = Field(..., max_length=_MAX_EMAIL_CHARS)
    message: str | None = Field(default=None, max_length=_MAX_MESSAGE_CHARS)


class RequestAccessResponse(BaseModel):
    status: str = "ok"


def _format_html_body(email: str, timestamp: str, message: str) -> str:
    safe_message_block = (
        f"<p><strong>Message:</strong></p><p>{escape(message).replace(chr(10), '<br>')}</p>"
        if message
        else ""
    )
    return build_html_email(
        application_name=ONYX_DEFAULT_APPLICATION_NAME,
        heading="New access request",
        message=(
            f"<p><strong>Email:</strong> {escape(email)}</p>"
            f"<p><strong>Requested at:</strong> {escape(timestamp)} UTC</p>"
            f"{safe_message_block}"
        ),
    )


def _format_text_body(email: str, timestamp: str, message: str) -> str:
    body = f"New access request\n\nEmail: {email}\nRequested at: {timestamp} UTC\n"
    if message:
        body += f"\nMessage:\n{message}\n"
    return body


@router.post("/request-access")
async def request_access(
    body: RequestAccessBody, request: Request
) -> RequestAccessResponse:
    try:
        validated = validate_email(body.email, check_deliverability=False)
    except EmailNotValidError as e:
        raise OnyxError(OnyxErrorCode.INVALID_INPUT, f"Invalid email: {e}")

    normalized_email = validated.normalized.lower()

    await enforce_request_access_rate_limit(request, normalized_email)

    if not EMAIL_CONFIGURED:
        # Don't reveal config state to the caller. Logs let ops notice.
        logger.error(
            "request-access invoked but email is not configured "
            "(SMTP/SendGrid not set). Skipping send for email=%s",
            normalized_email,
        )
        return RequestAccessResponse()

    sanitized_message = (body.message or "").strip()[:_MAX_MESSAGE_CHARS]
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    try:
        logo = OnyxRuntime.get_emailable_logo()
        send_email(
            user_email=REQUEST_ACCESS_ADMIN_EMAIL,
            subject=f"Onyx access request: {normalized_email}",
            html_body=_format_html_body(normalized_email, timestamp, sanitized_message),
            text_body=_format_text_body(normalized_email, timestamp, sanitized_message),
            mail_from=EMAIL_FROM,
            inline_png=("logo.png", logo.data),
        )
    except Exception:
        # Swallow delivery failures so the caller can't enumerate mail-infra
        # state. Loud log instead — request-access volume is low enough that
        # an alert on this line is cheap.
        logger.exception("Failed to send request-access email for %s", normalized_email)

    return RequestAccessResponse()
