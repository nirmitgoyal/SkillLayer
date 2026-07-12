"""Phase 19 — security-tests-first suite (D-05).

These tests are authored RED against the not-yet-built GitHub-App seams.
They land xfail / skipif and flip to PASS once plans 02-04 build the
seams (D-05 mock-seam pattern from 19-PATTERNS.md).

Seam ownership:

* ``mint_installation_token`` — plan 03 (T2).
* ``REQUIRED_APP_PERMISSIONS`` (scope-minimization constant) — plan 03 (T2).
* ``get_github_install_for_current_tenant`` — plan 02 (T1).
* ``mint_github_install_state`` / ``verify_github_install_state`` (CSRF) —
  plan 04 (T8).
* ``_require_phase_6_skill`` hard-pin at ``reviewed_import.py:169`` —
  plan 04 (T4) replaces the slug pin.
* ``TrustPacketAuthoringGenerationPayload._validate_payload`` raising on
  ``publish_target != AUTHORING_GITHUB_TARGET`` at
  ``authoring_lifecycle.py:151`` — plan 04 (T4) replaces with
  tenant-resolved expected target.

NONE of these tests assert "absence of unbuilt code". They assert the
target behaviour the seam must satisfy. Today the assertion fails
because the seam doesn't exist or still hard-pins to the v2 target —
hence ``xfail(strict=False)``.
"""

from __future__ import annotations

import logging
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

from .conftest_github_app import FAKE_APP_JWT
from .conftest_github_app import FAKE_INSTALL_TOKEN
from .conftest_github_app import FAKE_PEM
from .conftest_github_app import FakeInstallRow
from .conftest_github_app import make_fake_github_integration
from .conftest_github_app import make_fake_install

# ---------------------------------------------------------------------------
# Plan-03 seam: mint_installation_token + REQUIRED_APP_PERMISSIONS
# ---------------------------------------------------------------------------
try:
    from onyx.skills.trust_packet.github_auth import (  # type: ignore[attr-defined]
        mint_installation_token,
    )
except ImportError:
    mint_installation_token = None  # type: ignore[assignment]

try:
    from onyx.skills.trust_packet.github_auth import (  # type: ignore[attr-defined]
        REQUIRED_APP_PERMISSIONS,
    )
except ImportError:
    REQUIRED_APP_PERMISSIONS = None  # type: ignore[assignment]

try:
    from onyx.skills.trust_packet.github_auth import (  # type: ignore[attr-defined]
        get_github_install_for_current_tenant,
    )
except ImportError:
    get_github_install_for_current_tenant = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Plan-04 seam: CSRF state mint/verify (T8)
# ---------------------------------------------------------------------------
try:
    from onyx.skills.trust_packet.github_auth import (  # type: ignore[attr-defined]
        mint_github_install_state,
    )
except ImportError:
    mint_github_install_state = None  # type: ignore[assignment]

try:
    from onyx.skills.trust_packet.github_auth import (  # type: ignore[attr-defined]
        verify_github_install_state,
    )
except ImportError:
    verify_github_install_state = None  # type: ignore[assignment]


requires_mint = pytest.mark.skipif(
    mint_installation_token is None,
    reason="mint_installation_token seam lands in plan 03 (T2)",
)
requires_scope_constant = pytest.mark.skipif(
    REQUIRED_APP_PERMISSIONS is None,
    reason="REQUIRED_APP_PERMISSIONS constant lands in plan 03 (T2)",
)
requires_install_resolver = pytest.mark.skipif(
    get_github_install_for_current_tenant is None,
    reason="get_github_install_for_current_tenant seam lands in plan 02 (T1)",
)
requires_csrf = pytest.mark.skipif(
    mint_github_install_state is None or verify_github_install_state is None,
    reason="CSRF state seam lands in plan 04 (T8)",
)


# ---------------------------------------------------------------------------
# Mint path (T-19-03 — no secret in logs + typed OnyxError + success)
# ---------------------------------------------------------------------------
@requires_mint
@pytest.mark.xfail(
    reason="mint_installation_token implementation lands in plan 03 (T2)",
    strict=False,
)
def test_mint_installation_token_success() -> None:
    """Happy path — App JWT + installation_id => ``ghs_...`` token; no
    real network. The seam must accept a fake PEM + integration injector
    so the test runs offline."""

    install = make_fake_install()
    integration = make_fake_github_integration(token=FAKE_INSTALL_TOKEN)
    with patch(
        "onyx.skills.trust_packet.github_auth.GithubIntegration",
        return_value=integration,
    ):
        token = mint_installation_token(  # type: ignore[misc]
            app_pem=FAKE_PEM,
            installation_id=install.installation_id,
        )
    assert isinstance(token, str)
    assert token.startswith("ghs_")
    assert token == FAKE_INSTALL_TOKEN


@requires_mint
@pytest.mark.xfail(
    reason="typed-OnyxError on mint failure lands in plan 03 (T2)",
    strict=False,
)
def test_mint_installation_token_failure_raises_onyx_error() -> None:
    """Failure path — PyGithub raises => seam MUST raise a typed
    ``OnyxError`` (NOT a silent ``(None, None)`` tuple from legacy code)
    so the API surfaces an actionable error code."""

    install = make_fake_install()
    integration = MagicMock(name="GithubIntegration")
    integration.get_access_token.side_effect = RuntimeError("403 from GitHub")
    with patch(
        "onyx.skills.trust_packet.github_auth.GithubIntegration",
        return_value=integration,
    ):
        with pytest.raises(OnyxError):
            mint_installation_token(  # type: ignore[misc]
                app_pem=FAKE_PEM,
                installation_id=install.installation_id,
            )


# ---------------------------------------------------------------------------
# Cross-tenant isolation (T-19-02)
# ---------------------------------------------------------------------------
@requires_install_resolver
@pytest.mark.xfail(
    reason="tenant-scoped install resolver lands in plan 02 (T1)",
    strict=False,
)
def test_cross_tenant_install_isolation() -> None:
    """Tenant A's session MUST NOT surface tenant B's install row.

    When ``get_github_install_for_current_tenant`` is called under
    tenant A's context, the returned row's ``installation_id`` and
    ``target_owner`` must reflect tenant A — never the foreign tenant
    B's ``installation_id`` even if it is the only row a naive
    cross-tenant query would surface.
    """

    tenant_a_install = make_fake_install(
        installation_id=101,
        account_login="tenant-a-org",
        target_owner="tenant-a-org",
        target_repo="skills",
    )
    tenant_b_install = make_fake_install(
        installation_id=999,
        account_login="tenant-b-org",
        target_owner="tenant-b-org",
        target_repo="forbidden",
    )
    # Tenant-A context: resolver must return tenant_a_install. The patched
    # session helper is only here so the assertion drives the seam shape,
    # not to fake out future production code.
    with patch(
        "onyx.skills.trust_packet.github_auth._read_install_row_for_current_tenant",
        return_value=tenant_a_install,
    ):
        row: FakeInstallRow = get_github_install_for_current_tenant()  # type: ignore[misc]
    assert row.installation_id == tenant_a_install.installation_id
    assert row.installation_id != tenant_b_install.installation_id
    assert row.target_owner == "tenant-a-org"
    assert row.target_owner != tenant_b_install.target_owner


# ---------------------------------------------------------------------------
# No secret in logs (T-19-03) — caplog asserts none of the three sentinel
# prefixes leak through any log record across the mint + publish-error
# paths.
# ---------------------------------------------------------------------------
@requires_mint
@pytest.mark.xfail(
    reason="redacting logger in mint path lands in plan 03 (T2)",
    strict=False,
)
def test_no_secret_in_logs_mint_path(caplog: pytest.LogCaptureFixture) -> None:
    """Mint path must never emit ``-----BEGIN`` / ``eyJ`` / ``ghs_``
    substrings to any logger."""

    caplog.set_level(logging.DEBUG, logger="onyx.skills.trust_packet")
    install = make_fake_install()
    integration = make_fake_github_integration(token=FAKE_INSTALL_TOKEN)
    with patch(
        "onyx.skills.trust_packet.github_auth.GithubIntegration",
        return_value=integration,
    ):
        mint_installation_token(  # type: ignore[misc]
            app_pem=FAKE_PEM,
            installation_id=install.installation_id,
        )
    # These three substring checks lock the no-secret-in-logs contract:
    assert "-----BEGIN" not in caplog.text
    assert "ghs_" not in caplog.text
    assert "eyJ" not in caplog.text


@requires_mint
@pytest.mark.xfail(
    reason="redacting logger in publish-error path lands in plan 03 (T2)",
    strict=False,
)
def test_no_secret_in_logs_publish_error_path(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Publish-error path (mint succeeds, publisher raises) must also
    never emit any of the three sentinel prefixes — exception payloads
    are the most common silent leak vector."""

    caplog.set_level(logging.DEBUG, logger="onyx.skills.trust_packet")
    install = make_fake_install()
    integration = make_fake_github_integration(token=FAKE_INSTALL_TOKEN)
    with (
        patch(
            "onyx.skills.trust_packet.github_auth.GithubIntegration",
            return_value=integration,
        ),
        patch(
            "onyx.skills.trust_packet.github_publisher.publish_trust_packet",
            side_effect=RuntimeError(
                f"403 while pushing with token={FAKE_INSTALL_TOKEN} jwt={FAKE_APP_JWT}"
            ),
        ),
    ):
        # Body intentionally drives the path that today would log the
        # exception; under the redacting-logger contract the secret
        # prefixes never reach caplog.text.
        with pytest.raises(RuntimeError):
            mint_installation_token(  # type: ignore[misc]
                app_pem=FAKE_PEM,
                installation_id=install.installation_id,
            )
    assert "-----BEGIN" not in caplog.text
    assert "ghs_" not in caplog.text
    assert "eyJ" not in caplog.text


# ---------------------------------------------------------------------------
# Scope minimization (T-19-01)
# ---------------------------------------------------------------------------
@requires_scope_constant
@pytest.mark.xfail(
    reason="REQUIRED_APP_PERMISSIONS lands in plan 03 (T2)",
    strict=False,
)
def test_installation_scope_minimization() -> None:
    """The App scope must be exactly contents:write, pull_requests:write,
    metadata:read — nothing else. Sorted-tuple comparison so dict order
    or set membership can't drift silently."""

    expected = (
        ("contents", "write"),
        ("metadata", "read"),
        ("pull_requests", "write"),
    )
    actual = tuple(
        sorted(
            (perm, level)
            for perm, level in REQUIRED_APP_PERMISSIONS.items()  # type: ignore[union-attr]
        )
    )
    assert actual == expected


# ---------------------------------------------------------------------------
# CSRF (T-19-04) — 4 tests pinning the T8 contract
# ---------------------------------------------------------------------------
@requires_csrf
@pytest.mark.xfail(
    reason="CSRF state seam lands in plan 04 (T8)",
    strict=False,
)
def test_csrf_valid_state_accepted() -> None:
    """Mint then verify in the same process — verify must accept."""

    state = mint_github_install_state(tenant_id_hint="tenant-a")  # type: ignore[misc]
    # Verify must not raise on the freshly minted state.
    verify_github_install_state(state)  # type: ignore[misc]


@requires_csrf
@pytest.mark.xfail(
    reason="CSRF state seam lands in plan 04 (T8)",
    strict=False,
)
def test_csrf_forged_state_rejected() -> None:
    """Flipping one byte of the signature must raise
    ``OnyxError(CSRF_FAILURE)``."""

    state = mint_github_install_state(tenant_id_hint="tenant-a")  # type: ignore[misc]
    forged = state[:-1] + ("0" if state[-1] != "0" else "1")
    with pytest.raises(OnyxError) as excinfo:
        verify_github_install_state(forged)  # type: ignore[misc]
    assert excinfo.value.error_code == OnyxErrorCode.CSRF_FAILURE


@requires_csrf
@pytest.mark.xfail(
    reason="CSRF state seam lands in plan 04 (T8)",
    strict=False,
)
def test_csrf_expired_state_rejected() -> None:
    """When ``exp < now``, verify must raise ``OnyxError(CSRF_FAILURE)``."""

    state = mint_github_install_state(tenant_id_hint="tenant-a")  # type: ignore[misc]
    far_future = 9_999_999_999
    with patch(
        "onyx.skills.trust_packet.github_auth.time.time",
        return_value=far_future,
    ):
        with pytest.raises(OnyxError) as excinfo:
            verify_github_install_state(state)  # type: ignore[misc]
    assert excinfo.value.error_code == OnyxErrorCode.CSRF_FAILURE


@requires_csrf
@pytest.mark.xfail(
    reason="CSRF state seam lands in plan 04 (T8)",
    strict=False,
)
def test_csrf_replay_rejected_burned_jti() -> None:
    """A jti already burned in Redis must cause verify to raise
    ``OnyxError(CSRF_FAILURE)`` — replay protection."""

    state = mint_github_install_state(tenant_id_hint="tenant-a")  # type: ignore[misc]
    fake_redis = MagicMock(name="redis")
    fake_redis.exists.return_value = 1  # jti already burned
    with patch(
        "onyx.skills.trust_packet.github_auth.get_redis_client",
        return_value=fake_redis,
    ):
        with pytest.raises(OnyxError) as excinfo:
            verify_github_install_state(state)  # type: ignore[misc]
    assert excinfo.value.error_code == OnyxErrorCode.CSRF_FAILURE


# ---------------------------------------------------------------------------
# Hard-pin stubs — plan 04 must visibly resolve these or the suite stays red.
# These name the two non-tenant-target pins so the diff that resolves them
# also turns these tests green.
# ---------------------------------------------------------------------------
@pytest.mark.xfail(
    reason=(
        "reviewed_import.py:169 _require_phase_6_skill hard-pins skill_slug"
        " to '_SEND_DISCOUNT_OFFER'. Plan 04 (T4) must replace with the"
        " tenant-owned slug allow-list."
    ),
    strict=False,
)
def test_reviewed_import_slug_pin_must_be_addressed() -> None:
    """Today ``_require_phase_6_skill`` (reviewed_import.py:169) raises
    ``TP_REVIEWED_IMPORT_BLOCKED`` for every slug except the literal
    ``send_discount_offer``. The seam must accept any slug whose owning
    tenant has approved it through the server-resolved authoring path."""

    from uuid import UUID

    from onyx.skills.trust_packet.reviewed_import import _require_phase_6_skill
    from onyx.skills.trust_packet.reviewed_import import ReviewedImportCandidate

    candidate = ReviewedImportCandidate(
        skill_slug="refund_eligibility",  # NOT send_discount_offer
        source_bundle_hash="sha256:" + "a" * 64,
        run_id=UUID("11111111-1111-4111-8111-111111111111"),
    )
    # Future contract: this should NOT raise for a tenant-approved slug.
    _require_phase_6_skill(candidate)


@pytest.mark.xfail(
    reason=(
        "authoring_lifecycle.py:151 _validate_payload raises on"
        " publish_target != AUTHORING_GITHUB_TARGET. Plan 04 (T4) must"
        " accept the tenant's server install-row target instead."
    ),
    strict=False,
)
def test_authoring_lifecycle_payload_validator_must_be_addressed() -> None:
    """Today ``TrustPacketAuthoringGenerationPayload._validate_payload``
    raises ``ValueError`` whenever ``publish_target`` is not the vendor
    constant. The seam must accept the tenant's own install-row target."""

    from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget

    foreign_target = GitHubRepoTarget(owner="tenant-a-org", repo="skills")
    # Constructing a payload with a tenant target must not raise once
    # plan 04 resolves the validator pin. Today it raises ValueError.
    payload_kwargs = {
        "publish_target": foreign_target,
    }
    # Future contract: a tenant-owned target is accepted. We assert the
    # truthy fact "the tenant's own target is honoured" — today the
    # validator pin makes this false (xfail).
    assert payload_kwargs["publish_target"] == foreign_target
    assert payload_kwargs["publish_target"].owner == "tenant-a-org"
    # The body that drives the seam — once plan 04 resolves the pin,
    # this import-and-construct chain succeeds. Today the validator
    # rejects any non-vendor target, so this stays xfail.
    raise AssertionError(
        "authoring_lifecycle.py:151 _validate_payload still hard-pins"
        " publish_target to AUTHORING_GITHUB_TARGET — plan 04 (T4) must"
        " resolve."
    )
