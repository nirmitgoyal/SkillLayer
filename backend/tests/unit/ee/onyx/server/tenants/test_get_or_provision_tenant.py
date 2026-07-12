import asyncio
from unittest.mock import AsyncMock

import pytest

from ee.onyx.server.tenants import provisioning
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError


def test_invite_only_rejects_unmapped_email(monkeypatch: pytest.MonkeyPatch) -> None:
    """With self-serve disabled, an email that has no tenant mapping must be
    rejected — not silently provisioned a new tenant."""
    monkeypatch.setattr(provisioning, "MULTI_TENANT", True)
    monkeypatch.setattr(provisioning, "ALLOW_SELF_SERVE_TENANT_CREATION", False)

    def _raise_not_exists(email: str) -> str:  # noqa: ARG001
        raise provisioning.exceptions.UserNotExists()

    monkeypatch.setattr(provisioning, "get_tenant_id_for_email", _raise_not_exists)

    with pytest.raises(OnyxError) as exc_info:
        asyncio.run(provisioning.get_or_provision_tenant(email="new@company.com"))

    assert exc_info.value.error_code == OnyxErrorCode.EMAIL_NOT_ON_ALLOWLIST


def test_control_plane_not_notified_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no control plane configured, provisioning must NOT call it — the
    request would hit a nonexistent service and fail the whole signup."""
    monkeypatch.setattr(provisioning, "MULTI_TENANT", True)
    monkeypatch.setattr(provisioning, "ALLOW_SELF_SERVE_TENANT_CREATION", True)
    monkeypatch.setattr(provisioning, "DEV_MODE", False)
    monkeypatch.setattr(provisioning, "CONTROL_PLANE_ENABLED", False)

    def _raise_not_exists(email: str) -> str:  # noqa: ARG001
        raise provisioning.exceptions.UserNotExists()

    monkeypatch.setattr(provisioning, "get_tenant_id_for_email", _raise_not_exists)
    monkeypatch.setattr(
        provisioning, "get_available_tenant", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        provisioning, "create_tenant", AsyncMock(return_value="tenant_abc")
    )
    notify_mock = AsyncMock()
    monkeypatch.setattr(provisioning, "notify_control_plane", notify_mock)

    tenant_id = asyncio.run(
        provisioning.get_or_provision_tenant(email="founder@co.com")
    )

    assert tenant_id == "tenant_abc"
    notify_mock.assert_not_awaited()


def test_control_plane_notified_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a control plane IS enabled (and not dev mode), provisioning a new
    tenant must notify it."""
    monkeypatch.setattr(provisioning, "MULTI_TENANT", True)
    monkeypatch.setattr(provisioning, "ALLOW_SELF_SERVE_TENANT_CREATION", True)
    monkeypatch.setattr(provisioning, "DEV_MODE", False)
    monkeypatch.setattr(provisioning, "CONTROL_PLANE_ENABLED", True)

    def _raise_not_exists(email: str) -> str:  # noqa: ARG001
        raise provisioning.exceptions.UserNotExists()

    monkeypatch.setattr(provisioning, "get_tenant_id_for_email", _raise_not_exists)
    monkeypatch.setattr(
        provisioning, "get_available_tenant", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        provisioning, "create_tenant", AsyncMock(return_value="tenant_xyz")
    )
    notify_mock = AsyncMock()
    monkeypatch.setattr(provisioning, "notify_control_plane", notify_mock)

    tenant_id = asyncio.run(
        provisioning.get_or_provision_tenant(email="founder@co.com")
    )

    assert tenant_id == "tenant_xyz"
    notify_mock.assert_awaited_once()
