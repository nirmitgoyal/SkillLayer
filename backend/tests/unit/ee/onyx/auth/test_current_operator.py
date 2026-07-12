import asyncio
import types

import pytest

from ee.onyx.auth import users as ee_users
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError


def test_current_operator_allows_super_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ee_users, "SUPER_USERS", ["op@hq.com"])
    user = types.SimpleNamespace(email="op@hq.com")
    assert asyncio.run(ee_users.current_operator(user=user)) is user


def test_current_operator_rejects_non_super_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ee_users, "SUPER_USERS", ["op@hq.com"])
    user = types.SimpleNamespace(email="intruder@evil.com")
    with pytest.raises(OnyxError) as exc:
        asyncio.run(ee_users.current_operator(user=user))
    assert exc.value.error_code is OnyxErrorCode.INSUFFICIENT_PERMISSIONS
