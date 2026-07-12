"""Unit tests for the Plan-03 ``resolve_installation`` seam.

``resolve_installation`` reads the install account metadata with the App JWT
and lists the granted repos with an installation-scoped token. These tests
patch the PyGithub surface so they run offline, and lock the no-secret-in-logs
contract on the resolution path (it handles the same App PEM as the mint path).
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.github_auth import resolve_installation

from .conftest_github_app import FAKE_PEM


def _fake_integration(
    *,
    account_login: str = "acme",
    account_type: str = "Organization",
) -> MagicMock:
    """Stand-in for ``GithubIntegration`` covering the resolve call surface:
    ``get_app_installation(...).raw_data`` + ``get_github_for_installation``."""

    integration = MagicMock(name="GithubIntegration")
    integration.get_app_installation.return_value = SimpleNamespace(
        raw_data={"account": {"login": account_login, "type": account_type}}
    )
    integration.get_github_for_installation.return_value = SimpleNamespace(
        requester=MagicMock(name="Requester")
    )
    return integration


def _patch_resolution(
    integration: MagicMock,
    repo_full_names: tuple[str, ...] = ("acme/skills",),
) -> tuple[Any, Any]:
    repos = [SimpleNamespace(full_name=name) for name in repo_full_names]
    fake_installation = MagicMock(name="Installation")
    fake_installation.get_repos.return_value = repos
    return (
        patch(
            "onyx.skills.trust_packet.github_auth.GithubIntegration",
            return_value=integration,
        ),
        patch(
            "onyx.skills.trust_packet.github_auth.Installation",
            return_value=fake_installation,
        ),
    )


def test_resolve_installation_success() -> None:
    """App JWT yields account; installation token yields the granted repos."""
    integration = _fake_integration()
    gi_patch, inst_patch = _patch_resolution(
        integration, repo_full_names=("acme/skills", "acme/playbooks")
    )
    with gi_patch, inst_patch:
        resolution = resolve_installation(app_pem=FAKE_PEM, installation_id=42)
    assert resolution.account_login == "acme"
    assert resolution.account_type == "Organization"
    assert resolution.granted_repos == ["acme/skills", "acme/playbooks"]


def test_resolve_installation_no_repos_is_empty_list() -> None:
    """An installation that grants no repos resolves to an empty list (the
    caller maps this to NO_REPOS_GRANTED) — never a crash."""
    integration = _fake_integration()
    gi_patch, inst_patch = _patch_resolution(integration, repo_full_names=())
    with gi_patch, inst_patch:
        resolution = resolve_installation(app_pem=FAKE_PEM, installation_id=42)
    assert resolution.granted_repos == []


def test_resolve_installation_failure_raises_typed_onyx_error() -> None:
    """A PyGithub error becomes a typed, redacted ``OnyxError`` — not a bare
    exception that would surface as a 500."""
    integration = MagicMock(name="GithubIntegration")
    integration.get_app_installation.side_effect = RuntimeError("403 from GitHub")
    with patch(
        "onyx.skills.trust_packet.github_auth.GithubIntegration",
        return_value=integration,
    ):
        with pytest.raises(OnyxError):
            resolve_installation(app_pem=FAKE_PEM, installation_id=42)


def test_resolve_installation_no_secret_in_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The resolution path must never emit the App-PEM ``-----BEGIN`` prefix
    even when the underlying call fails."""
    caplog.set_level(logging.DEBUG, logger="onyx.skills.trust_packet")
    integration = MagicMock(name="GithubIntegration")
    integration.get_app_installation.side_effect = RuntimeError(
        f"boom with pem={FAKE_PEM}"
    )
    with patch(
        "onyx.skills.trust_packet.github_auth.GithubIntegration",
        return_value=integration,
    ):
        with pytest.raises(OnyxError):
            resolve_installation(app_pem=FAKE_PEM, installation_id=42)
    assert "-----BEGIN" not in caplog.text
