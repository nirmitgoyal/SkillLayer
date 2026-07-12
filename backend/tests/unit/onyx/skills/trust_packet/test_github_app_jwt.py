"""Regression tests for the App-JWT mint path.

The existing resolve/mint tests mock the whole PyGithub surface
(``GithubIntegration`` / ``Installation``), so they never exercise
``AppAuth.create_jwt`` — the spot where the JWT issuer (``iss``) is set. That
blind spot let a production-only ``TypeError`` ship: PyJWT >= 2.10 rejects a
non-string ``iss``, and PyGithub passes ``app_id`` straight through, so an
``int`` ``GITHUB_APP_ID`` made every App-JWT mint raise
``TypeError: Issuer (iss) must be a string.``

These tests patch only the raw HTTP transport
(``Requester.__requestRaw``) so the genuine auth path — including
``create_jwt`` under the installed PyJWT — runs for real.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from github.Requester import Requester

from onyx.skills.trust_packet.github_auth import GITHUB_APP_ID_ENV
from onyx.skills.trust_packet.github_auth import GITHUB_APP_PRIVATE_KEY_ENV
from onyx.skills.trust_packet.github_auth import mint_installation_token

# A real (throwaway) RSA key — required because create_jwt actually RS256-signs.
_REAL_PEM: str = (
    rsa.generate_private_key(public_exponent=65537, key_size=2048)
    .private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    .decode()
)

_RAW = "_Requester__requestRaw"


def _fake_transport_capturing_jwt(captured: dict[str, Any]) -> Any:
    """Stand in for the raw HTTP layer: record the App JWT from the
    Authorization header (proving create_jwt ran) and return a minted token."""

    def _raw(
        _self: Requester,
        _cnx: Any,
        _verb: str,
        _url: str,
        request_headers: dict[str, str],
        _input: Any,
    ) -> tuple[int, dict[str, str], str]:
        auth = request_headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            captured["app_jwt"] = auth[len("Bearer ") :]
        body = json.dumps(
            {
                "token": "ghs_minted_for_tests",
                "expires_at": "2099-01-01T00:00:00Z",
                "permissions": {"contents": "write"},
            }
        )
        return 201, {}, body

    return _raw


def test_mint_uses_string_iss_under_installed_pyjwt(
    monkeypatch: Any,
) -> None:
    """A numeric ``GITHUB_APP_ID`` env must still mint a token: the issuer
    handed to PyJWT must be a string, not the int it parses to. This fails on
    the int-``iss`` regression and passes once the call site casts to str."""
    monkeypatch.setenv(GITHUB_APP_ID_ENV, "3124955")
    monkeypatch.setenv(GITHUB_APP_PRIVATE_KEY_ENV, _REAL_PEM)

    captured: dict[str, Any] = {}
    with patch.object(Requester, _RAW, _fake_transport_capturing_jwt(captured)):
        token = mint_installation_token(app_pem=_REAL_PEM, installation_id=42)

    assert token == "ghs_minted_for_tests"
    # The signed App JWT actually reached the wire and carries a string iss.
    decoded = jwt.decode(captured["app_jwt"], options={"verify_signature": False})
    assert decoded["iss"] == "3124955"
    assert isinstance(decoded["iss"], str)
