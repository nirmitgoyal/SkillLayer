from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from fastapi import Request

from onyx.auth import otp_rate_limit as rl
from onyx.auth.otp_rate_limit import enforce_otp_request_rate_limit
from onyx.error_handling.exceptions import OnyxError


def _make_request(client_host: str = "1.2.3.4") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/otp/request",
            "headers": [],
            "client": (client_host, 54321),
        }
    )


def _fake_pipeline_redis(ip_count: int, email_count: int) -> MagicMock:
    pipeline = MagicMock()
    pipeline.incr = MagicMock()
    pipeline.expire = MagicMock()
    pipeline.execute = AsyncMock(return_value=[ip_count, 1, email_count, 1])
    redis = MagicMock()
    redis.pipeline = MagicMock(return_value=pipeline)
    return redis


@pytest.mark.asyncio
async def test_allows_under_limit() -> None:
    fake = _fake_pipeline_redis(ip_count=1, email_count=1)
    with patch.object(rl, "get_async_redis_connection", AsyncMock(return_value=fake)):
        await enforce_otp_request_rate_limit(_make_request(), "a@b.com")


@pytest.mark.asyncio
async def test_rejects_over_ip_limit() -> None:
    fake = _fake_pipeline_redis(
        ip_count=rl.EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR + 1, email_count=1
    )
    with patch.object(rl, "get_async_redis_connection", AsyncMock(return_value=fake)):
        with pytest.raises(OnyxError) as exc:
            await enforce_otp_request_rate_limit(_make_request(), "a@b.com")
    assert exc.value.error_code.status_code == 429


@pytest.mark.asyncio
async def test_rejects_over_email_limit() -> None:
    fake = _fake_pipeline_redis(
        ip_count=1, email_count=rl.EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR + 1
    )
    with patch.object(rl, "get_async_redis_connection", AsyncMock(return_value=fake)):
        with pytest.raises(OnyxError):
            await enforce_otp_request_rate_limit(_make_request(), "a@b.com")


@pytest.mark.asyncio
async def test_fails_open_on_redis_error() -> None:
    with patch.object(
        rl,
        "get_async_redis_connection",
        AsyncMock(side_effect=RuntimeError("redis down")),
    ):
        await enforce_otp_request_rate_limit(_make_request(), "a@b.com")


def _fake_verify_pipeline_redis(ip_count: int) -> MagicMock:
    pipeline = MagicMock()
    pipeline.incr = MagicMock()
    pipeline.expire = MagicMock()
    pipeline.execute = AsyncMock(return_value=[ip_count, True])
    redis = MagicMock()
    redis.pipeline = MagicMock(return_value=pipeline)
    return redis


@pytest.mark.asyncio
async def test_verify_rate_limit_under_cap_passes() -> None:
    fake = _fake_verify_pipeline_redis(ip_count=3)
    with (
        patch.object(rl, "get_async_redis_connection", AsyncMock(return_value=fake)),
        patch.object(rl, "EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR", 60),
    ):
        await rl.enforce_otp_verify_rate_limit(_make_request())


@pytest.mark.asyncio
async def test_verify_rate_limit_over_cap_raises() -> None:
    fake = _fake_verify_pipeline_redis(ip_count=61)
    with (
        patch.object(rl, "get_async_redis_connection", AsyncMock(return_value=fake)),
        patch.object(rl, "EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR", 60),
    ):
        with pytest.raises(OnyxError):
            await rl.enforce_otp_verify_rate_limit(_make_request())


@pytest.mark.asyncio
async def test_verify_rate_limit_fails_open_on_redis_error() -> None:
    with patch.object(
        rl,
        "get_async_redis_connection",
        AsyncMock(side_effect=RuntimeError("redis down")),
    ):
        # Must NOT raise — losing rate-limiting beats blocking a real login.
        await rl.enforce_otp_verify_rate_limit(_make_request())
