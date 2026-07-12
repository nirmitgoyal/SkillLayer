import pytest

from onyx.configs.constants import AuthType
from onyx.server.manage import get_state


@pytest.mark.asyncio
async def test_auth_type_reports_otp_enabled(monkeypatch) -> None:
    # Avoid the has-users DB lookup branch (not under test here); CLOUD skips it.
    monkeypatch.setattr(get_state, "AUTH_TYPE", AuthType.CLOUD, raising=False)
    # Avoid the anonymous-user-enabled Redis lookup (not under test here).
    monkeypatch.setattr(
        get_state, "anonymous_user_enabled", lambda: False, raising=False
    )
    monkeypatch.setattr(get_state, "EMAIL_OTP_LOGIN_ENABLED", True, raising=False)
    monkeypatch.setattr(get_state, "EMAIL_CONFIGURED", True, raising=False)
    resp = await get_state.get_auth_type()
    assert resp.email_otp_login_enabled is True


@pytest.mark.asyncio
async def test_auth_type_reports_otp_disabled_when_no_email(monkeypatch) -> None:
    monkeypatch.setattr(get_state, "AUTH_TYPE", AuthType.CLOUD, raising=False)
    monkeypatch.setattr(
        get_state, "anonymous_user_enabled", lambda: False, raising=False
    )
    monkeypatch.setattr(get_state, "EMAIL_OTP_LOGIN_ENABLED", True, raising=False)
    monkeypatch.setattr(get_state, "EMAIL_CONFIGURED", False, raising=False)
    resp = await get_state.get_auth_type()
    assert resp.email_otp_login_enabled is False
