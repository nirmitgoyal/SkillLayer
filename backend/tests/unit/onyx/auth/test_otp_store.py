from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.auth import otp_store
from onyx.auth.otp_store import issue_code
from onyx.auth.otp_store import OtpVerifyResult
from onyx.auth.otp_store import verify_code


class _FakeRedis:
    """Minimal dict-backed async Redis supporting the ops otp_store uses."""

    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.counters: dict[str, int] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:  # noqa: ARG002
        self.store[key] = value.encode("utf-8")

    async def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)
        self.counters.pop(key, None)

    async def incr(self, key: str) -> int:
        self.counters[key] = self.counters.get(key, 0) + 1
        return self.counters[key]

    async def expire(self, key: str, seconds: int) -> None:  # noqa: ARG002
        return None


@pytest.mark.asyncio
async def test_issue_then_verify_ok_and_single_use() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        code = await issue_code("a@b.com")
        assert len(code) == 6 and code.isdigit()
        # code is never stored in clear
        assert code.encode("utf-8") not in fake.store.values()
        assert await verify_code("a@b.com", code) == OtpVerifyResult.OK
        # single-use: second verify with the same code is now EXPIRED
        assert await verify_code("a@b.com", code) == OtpVerifyResult.EXPIRED


@pytest.mark.asyncio
async def test_wrong_code_is_invalid_then_caps_out() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        await issue_code("a@b.com")
        for _ in range(5):
            assert await verify_code("a@b.com", "000000") in (
                OtpVerifyResult.INVALID,
                OtpVerifyResult.TOO_MANY_ATTEMPTS,
            )
        # 6th attempt (or once cap exceeded) burns the code
        assert await verify_code("a@b.com", "000000") == OtpVerifyResult.EXPIRED


@pytest.mark.asyncio
async def test_verify_without_issue_is_expired() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        assert await verify_code("nobody@b.com", "123456") == OtpVerifyResult.EXPIRED


def _fake_redis_mock() -> MagicMock:
    redis = MagicMock()
    redis.set = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.delete = AsyncMock()
    return redis


@pytest.mark.asyncio
async def test_issue_code_stashes_plaintext_only_when_seam_on() -> None:
    redis = _fake_redis_mock()
    with (
        patch.object(
            otp_store, "get_async_redis_connection", AsyncMock(return_value=redis)
        ),
        patch.object(otp_store, "_otp_test_seam_enabled", return_value=True),
    ):
        await otp_store.issue_code("user@example.com")

    keys_set = [call.args[0] for call in redis.set.call_args_list]
    assert "otp_login:test_code:user@example.com" in keys_set


@pytest.mark.asyncio
async def test_issue_code_no_plaintext_when_seam_off() -> None:
    redis = _fake_redis_mock()
    with (
        patch.object(
            otp_store, "get_async_redis_connection", AsyncMock(return_value=redis)
        ),
        patch.object(otp_store, "_otp_test_seam_enabled", return_value=False),
    ):
        await otp_store.issue_code("user@example.com")

    keys_set = [call.args[0] for call in redis.set.call_args_list]
    assert "otp_login:test_code:user@example.com" not in keys_set


@pytest.mark.asyncio
async def test_read_test_code_returns_none_when_seam_off() -> None:
    with patch.object(otp_store, "_otp_test_seam_enabled", return_value=False):
        assert await otp_store.read_test_code("user@example.com") is None
