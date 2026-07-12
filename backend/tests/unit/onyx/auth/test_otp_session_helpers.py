from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.auth import users as users_mod
from onyx.auth.users import resolve_eligible_tenant_for_otp


@pytest.mark.asyncio
async def test_eligible_when_mapping_resolves_in_mt() -> None:
    resolver = MagicMock(return_value="tenant_abc")
    with (
        patch.object(users_mod, "MULTI_TENANT", True),
        patch.object(
            users_mod, "fetch_ee_implementation_or_noop", return_value=resolver
        ),
    ):
        assert await resolve_eligible_tenant_for_otp("a@corp.com") == "tenant_abc"


@pytest.mark.asyncio
async def test_ineligible_when_no_mapping_in_mt() -> None:
    resolver = MagicMock(side_effect=Exception("UserNotExists"))
    with (
        patch.object(users_mod, "MULTI_TENANT", True),
        patch.object(
            users_mod, "fetch_ee_implementation_or_noop", return_value=resolver
        ),
    ):
        assert await resolve_eligible_tenant_for_otp("ghost@corp.com") is None
