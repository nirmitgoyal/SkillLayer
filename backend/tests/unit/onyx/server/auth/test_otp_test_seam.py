from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest
from fastapi import Request

from onyx.server.auth import otp_login


def _get_request() -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/auth/otp/test/last-code",
        "headers": [],
        "query_string": b"email=user@example.com",
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_last_code_404_when_seam_off() -> None:
    with patch.object(otp_login, "read_test_code", AsyncMock(return_value=None)):
        resp = await otp_login.otp_test_last_code("user@example.com")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_last_code_returns_code_when_present() -> None:
    with patch.object(otp_login, "read_test_code", AsyncMock(return_value="123456")):
        resp = await otp_login.otp_test_last_code("user@example.com")
    assert resp.status_code == 200
    assert b"123456" in resp.body
