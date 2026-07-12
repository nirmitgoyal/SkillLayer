from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from httpx import AsyncClient

from onyx.auth.otp_store import OtpVerifyResult
from onyx.server.auth import otp_login


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(otp_login.router)
    from onyx.error_handling.exceptions import register_onyx_exception_handlers

    register_onyx_exception_handlers(app)  # maps OnyxError -> {error_code, detail}
    return app


@pytest.mark.asyncio
async def test_request_eligible_sends_code_generic_200() -> None:
    with (
        patch.object(otp_login, "CAPTCHA_ENABLED", False),
        patch.object(otp_login, "EMAIL_CONFIGURED", True),
        patch.object(otp_login, "enforce_otp_request_rate_limit", AsyncMock()),
        patch.object(
            otp_login,
            "resolve_eligible_tenant_for_otp",
            AsyncMock(return_value="tenant_abc"),
        ),
        patch.object(otp_login, "issue_code", AsyncMock(return_value="123456")),
        patch.object(otp_login, "send_login_code_email") as send,
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post("/auth/otp/request", json={"email": "a@corp.com"})
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    send.assert_called_once()


@pytest.mark.asyncio
async def test_request_ineligible_no_send_same_200() -> None:
    with (
        patch.object(otp_login, "CAPTCHA_ENABLED", False),
        patch.object(otp_login, "EMAIL_CONFIGURED", True),
        patch.object(otp_login, "enforce_otp_request_rate_limit", AsyncMock()),
        patch.object(
            otp_login,
            "resolve_eligible_tenant_for_otp",
            AsyncMock(return_value=None),
        ),
        patch.object(otp_login, "issue_code", AsyncMock()) as issue,
        patch.object(otp_login, "send_login_code_email") as send,
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post("/auth/otp/request", json={"email": "ghost@corp.com"})
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}  # identical to eligible
    issue.assert_not_called()
    send.assert_not_called()


@pytest.mark.asyncio
async def test_verify_bad_code_returns_400_error_code() -> None:
    with (
        patch.object(
            otp_login,
            "verify_code",
            AsyncMock(return_value=OtpVerifyResult.INVALID),
        ),
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post(
                "/auth/otp/verify", json={"email": "a@corp.com", "code": "000000"}
            )
    assert r.status_code == 400
    assert r.json()["error_code"] == "OTP_INVALID_OR_EXPIRED"
