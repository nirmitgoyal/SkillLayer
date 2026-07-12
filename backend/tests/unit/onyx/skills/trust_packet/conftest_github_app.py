"""Shared fixtures for the Phase 19 GitHub-App security suite.

This module is intentionally NOT named ``conftest.py`` — pytest must not
auto-discover it. Sibling tests in this directory import the helpers
explicitly:

    from .conftest_github_app import (
        FakeInstallRow,
        FAKE_PEM,
        FAKE_APP_JWT,
        FAKE_INSTALL_TOKEN,
        make_fake_install,
        make_fake_github_integration,
    )

The fixtures stand in for the not-yet-built ``onyx.skills.trust_packet.github_auth``
seams introduced by plans 19-02..19-04 (D-05 mock-seam pattern):

* ``FakeInstallRow`` — shape of the server-side install row that will land
  with the schema-per-tenant migration in plan 02.
* Sentinel ``FAKE_PEM`` / ``FAKE_APP_JWT`` / ``FAKE_INSTALL_TOKEN`` strings —
  carry the ``-----BEGIN`` / ``eyJ`` / ``ghs_`` prefixes so caplog
  no-secret-in-logs tests can assert these prefixes never leak.
* ``make_fake_github_integration`` — drop-in for the PyGithub
  ``GithubIntegration`` object that will be patched in plan 03 (T2).
"""

from __future__ import annotations

from typing import NamedTuple
from unittest.mock import MagicMock

# Sentinel material — distinctive substrings so caplog assertions can prove
# they never reach log output. These are NEVER real credentials.
FAKE_PEM: str = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "FAKE-PEM-FIXTURE-NEVER-LOG-NEVER-REAL\n"
    "-----END RSA PRIVATE KEY-----\n"
)
FAKE_APP_JWT: str = "eyJ.FAKE.app-jwt.eyJ.FAKE.PAYLOAD.FAKE.SIG"
FAKE_INSTALL_TOKEN: str = "ghs_FAKE_INSTALL_TOKEN_FOR_TESTS_ONLY"


class FakeInstallRow(NamedTuple):
    """Server-side install row shape — the schema-per-tenant migration in
    plan 02 will introduce the real table; tests pin its expected fields
    here so plan-02 can land it green."""

    installation_id: int
    account_login: str
    account_type: str
    target_owner: str
    target_repo: str


def make_fake_install(
    *,
    installation_id: int = 1,
    account_login: str = "tenant-a-org",
    account_type: str = "Organization",
    target_owner: str = "tenant-a-org",
    target_repo: str = "skills",
) -> FakeInstallRow:
    """Build a ``FakeInstallRow`` with sensible defaults for the active
    tenant. Override fields to construct foreign-tenant rows."""

    return FakeInstallRow(
        installation_id=installation_id,
        account_login=account_login,
        account_type=account_type,
        target_owner=target_owner,
        target_repo=target_repo,
    )


def make_fake_github_integration(
    token: str = FAKE_INSTALL_TOKEN,
) -> MagicMock:
    """Stand-in for ``github.GithubIntegration`` — never hits the network.

    Mirrors the PyGithub call surface the plan-03 ``mint_installation_token``
    seam will use: ``integration.get_access_token(installation_id).token``.
    """

    integration = MagicMock(name="GithubIntegration")
    integration.get_access_token.return_value.token = token
    integration.get_access_token.return_value.expires_at = None
    return integration


__all__ = [
    "FAKE_APP_JWT",
    "FAKE_INSTALL_TOKEN",
    "FAKE_PEM",
    "FakeInstallRow",
    "make_fake_github_integration",
    "make_fake_install",
]
