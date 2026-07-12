"""Shared GitHub authentication helpers for trust-packet workflows."""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from github import GithubIntegration
from github.Auth import AppAuth
from github.Installation import Installation

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

logger = logging.getLogger("onyx.skills.trust_packet")

TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES: Final[tuple[str, ...]] = (
    "TRUST_PACKET_GITHUB_TOKEN",
    "GITHUB_TOKEN",
)
TRUST_PACKET_GITHUB_PUBLISH_TOKEN_ENV_NAMES: Final[tuple[str, ...]] = (
    *TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES,
    "GH_TOKEN",
)


def github_token_from_env(
    env_names: Sequence[str] = TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES,
) -> str | None:
    for env_name in env_names:
        raw_value = os.environ.get(env_name)
        if raw_value and raw_value.strip():
            return raw_value.strip()
    return None


# Env-var names for the GitHub App credentials. The App private key is read
# from env, held only inside the AppAuth object, and NEVER logged (D-13).
GITHUB_APP_ID_ENV: Final[str] = "GITHUB_APP_ID"
GITHUB_APP_PRIVATE_KEY_ENV: Final[str] = "GITHUB_APP_PRIVATE_KEY"

# Minimal App scope the mint path relies on. The App is configured in GitHub
# to grant EXACTLY these permissions — nothing more. This constant is the
# anchor for the scope-minimization security test.
#   contents:write       — push branch files for the skill PR
#   pull_requests:write  — open / update the draft PR
#   metadata:read        — implicit, required by every App
REQUIRED_APP_PERMISSIONS: Final[dict[str, str]] = {
    "contents": "write",
    "pull_requests": "write",
    "metadata": "read",
}


def mint_installation_token(*, app_pem: str, installation_id: int) -> str:
    """Mint a fresh per-installation GitHub token from an App JWT.

    Mint-on-demand — NO caching anywhere (D-14); call this fresh each time a
    token is needed. ``AppAuth`` performs RS256 signing and backdates ``iat``
    to absorb clock skew, so DO NOT hand-roll the JWT.

    ``app_pem`` is the App private key PEM. It is held only inside the
    ``AppAuth`` object and is NEVER logged, str-formatted into a message, or
    embedded in a raised exception (D-13). On failure a generic, redacted
    ``OnyxError`` is raised and only ``type(exc).__name__`` is logged — never
    the full traceback.
    """
    try:
        app_id = int(os.environ.get(GITHUB_APP_ID_ENV, "0") or "0")
    except ValueError:
        app_id = 0

    try:
        # PyJWT >= 2.10 rejects a non-string ``iss`` claim, and PyGithub passes
        # ``app_id`` straight through as the JWT issuer — so hand AppAuth a str
        # (it accepts int|str) or every App-JWT mint raises a TypeError.
        auth = AppAuth(app_id=str(app_id), private_key=app_pem)
        integration = GithubIntegration(auth=auth)
        return integration.get_access_token(installation_id).token
    except OnyxError:
        raise
    except Exception as exc:
        logger.warning(
            "Failed to mint GitHub installation token installation_id=%s "
            "exception_type=%s",
            installation_id,
            type(exc).__name__,
        )
        raise OnyxError(
            OnyxErrorCode.BAD_GATEWAY,
            "Failed to mint GitHub installation token",
        ) from None


@dataclass(frozen=True)
class InstallationResolution:
    account_login: str
    account_type: str  # GitHub account type — "User" | "Organization"
    granted_repos: list[str]  # "owner/repo" full names the install can access


def resolve_installation(
    *, app_pem: str, installation_id: int
) -> InstallationResolution:
    """Resolve the account + repos a completed App installation can access.

    The account metadata is read with the App JWT (``GET /app/installations/
    {id}``); the granted repos are listed with an installation-scoped token
    (``GET /installation/repositories``) so the call carries installation auth,
    not the App JWT — the repositories endpoint rejects the App JWT.

    Mint-on-demand, NO caching (D-14). ``app_pem`` is held only inside the
    ``AppAuth`` object and is NEVER logged or embedded in a raised exception
    (D-13); on failure a redacted ``OnyxError`` is raised and only
    ``type(exc).__name__`` is logged.
    """
    try:
        app_id = int(os.environ.get(GITHUB_APP_ID_ENV, "0") or "0")
    except ValueError:
        app_id = 0

    try:
        # PyJWT >= 2.10 rejects a non-string ``iss`` claim, and PyGithub passes
        # ``app_id`` straight through as the JWT issuer — so hand AppAuth a str
        # (it accepts int|str) or every App-JWT mint raises a TypeError.
        auth = AppAuth(app_id=str(app_id), private_key=app_pem)
        integration = GithubIntegration(auth=auth)

        # Account login/type — App-JWT read against /app/installations/{id}.
        meta = integration.get_app_installation(installation_id)
        account = meta.raw_data.get("account") or {}
        account_login = str(account.get("login") or "")
        account_type = str(account.get("type") or "")

        # Granted repos — needs installation auth, so build an Installation
        # bound to the installation-scoped requester (the App JWT is rejected
        # by /installation/repositories).
        installation_client = integration.get_github_for_installation(installation_id)
        installation = Installation(
            requester=installation_client.requester,
            headers={},
            attributes={"id": installation_id},
            completed=False,
        )
        granted_repos = [str(repo.full_name) for repo in installation.get_repos()]
    except OnyxError:
        raise
    except Exception as exc:
        logger.warning(
            "Failed to resolve GitHub installation installation_id=%s "
            "exception_type=%s",
            installation_id,
            type(exc).__name__,
        )
        raise OnyxError(
            OnyxErrorCode.BAD_GATEWAY,
            "Failed to resolve GitHub installation",
        ) from None

    return InstallationResolution(
        account_login=account_login,
        account_type=account_type,
        granted_repos=granted_repos,
    )
