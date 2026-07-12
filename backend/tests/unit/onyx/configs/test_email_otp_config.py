from onyx.error_handling.error_codes import OnyxErrorCode


def test_otp_error_codes_exist_with_expected_status() -> None:
    assert OnyxErrorCode.OTP_INVALID_OR_EXPIRED.status_code == 400
    assert OnyxErrorCode.OTP_TOO_MANY_ATTEMPTS.status_code == 429
    assert OnyxErrorCode.OTP_RATE_LIMITED.status_code == 429


def test_otp_config_defaults_present() -> None:
    from onyx.configs import app_configs

    assert isinstance(app_configs.EMAIL_OTP_LOGIN_ENABLED, bool)
    assert app_configs.EMAIL_OTP_CODE_TTL_SECONDS == 600
    assert app_configs.EMAIL_OTP_MAX_ATTEMPTS == 5
    assert app_configs.EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR == 5
    assert app_configs.EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR == 20
