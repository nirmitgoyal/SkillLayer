import pytest

from onyx.auth.schemas import AuthBackend
from onyx.auth.users import require_redis_backend_for_otp


def test_guard_raises_when_otp_enabled_and_backend_not_redis() -> None:
    with pytest.raises(RuntimeError, match="AUTH_BACKEND=redis"):
        require_redis_backend_for_otp(True, AuthBackend.POSTGRES)


def test_guard_ok_when_otp_enabled_and_backend_redis() -> None:
    require_redis_backend_for_otp(True, AuthBackend.REDIS)


def test_guard_ok_when_otp_disabled_regardless_of_backend() -> None:
    require_redis_backend_for_otp(False, AuthBackend.POSTGRES)
