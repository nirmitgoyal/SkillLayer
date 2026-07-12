"""Regression test for the OTP-login auth check.

When ``EMAIL_OTP_LOGIN_ENABLED`` is set, ``main.py`` mounts the whole
``otp_login_router`` (request, verify, and the test seam). All three are
pre-auth by design, so they must be in ``PUBLIC_ENDPOINT_SPECS`` — otherwise
``check_router_auth`` raises ``RuntimeError`` at boot and every web dyno
crash-loops (which is exactly what took prod down when the flag was first
enabled with a redis backend).

This mounts the real router and asserts the auth check passes.
"""

from fastapi import FastAPI

from onyx.server.auth.otp_login import router as otp_login_router
from onyx.server.auth_check import check_router_auth


def test_otp_router_passes_auth_check() -> None:
    app = FastAPI()
    app.include_router(otp_login_router)

    # Must not raise RuntimeError("Did not find user dependency ...").
    check_router_auth(app)
