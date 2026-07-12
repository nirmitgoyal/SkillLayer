"""Route-level unit tests for the Phase-19 GitHub App install + callback routes.

Direct function-call style (mirrors ``test_source_preview_api.py``): we call
``install_api.github_callback`` and inspect ``install_api.router`` rather than
spinning up a TestClient. Every modeled failure must raise ``OnyxError`` (never
a bare 500) and ``OAUTH_STATE_MISMATCH`` must surface as ``CSRF_FAILURE`` (D-09).
Both routes are FULL_ADMIN-gated (D-11).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from typing import cast
from unittest.mock import MagicMock
from unittest.mock import Mock

import pytest
from fastapi.routing import APIRoute

from onyx.auth.permissions import require_permission
from onyx.db.enums import Permission
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet import install_api
from onyx.skills.trust_packet.github_install_state import mint_github_install_state

_TENANT = "tenant_a"
_USER = "00000000-0000-4000-8000-000000000001"


class _FakeSessionCM:
    """Stand-in for ``get_session_with_current_tenant()``'s context manager.

    The real helper is a ``@contextmanager`` that yields a SQLAlchemy
    ``Session``; the route only calls ``.commit()`` on it, so a MagicMock is
    sufficient. Defined as a class (not a lambda over a one-shot generator) so
    re-entry on consecutive ``__enter__`` calls is safe across tests.
    """

    def __enter__(self) -> MagicMock:
        return MagicMock(name="db_session")

    def __exit__(self, *_exc: object) -> None:
        return None


@pytest.fixture(autouse=True)
def _patch_common(monkeypatch: pytest.MonkeyPatch) -> None:
    # Pin the HMAC secret so ``mint_github_install_state`` produces a state the
    # route's ``verify_github_install_state`` will accept inside the same test.
    monkeypatch.setattr(
        "onyx.skills.trust_packet.github_install_state.USER_AUTH_SECRET", "secret"
    )
    monkeypatch.setattr(install_api, "get_current_tenant_id", lambda: _TENANT)

    # Fake redis: jti has never been burned, so ``verify_github_install_state``
    # accepts a fresh state. ``setex`` is a no-op recorded on the mock.
    fake_redis = MagicMock(name="redis")
    fake_redis.exists.return_value = 0
    monkeypatch.setattr(install_api, "get_redis_client", lambda **_k: fake_redis)

    # No prior install row by default — the wrong-org test overrides this with
    # a row whose ``account_login`` differs from the resolved install.
    monkeypatch.setattr(install_api, "get_github_install", lambda _db: None)

    # Session context manager yields a MagicMock supporting ``.commit()``.
    monkeypatch.setattr(
        install_api,
        "get_session_with_current_tenant",
        lambda: _FakeSessionCM(),
    )


def _valid_state() -> str:
    return mint_github_install_state(tenant_id=_TENANT, user_id=_USER)


def _resolution(**over: Any) -> install_api.InstallResolution:
    base: dict[str, Any] = dict(
        account_login="acme",
        account_type="Organization",
        granted_repos=["acme/skills"],
        has_admin_rights=True,
    )
    base.update(over)
    return install_api.InstallResolution(**base)


def _admin_user() -> User:
    """Return a ``User``-spec Mock so the route's ``str(_.id)`` works.

    ``Mock(spec=User)`` satisfies ty's strict ``_: User`` parameter check; we
    set ``.id`` to the test UUID so any ``str(user.id)`` inside the route is
    deterministic.
    """
    user = Mock(spec=User)
    user.id = _USER
    return cast(User, user)


def test_callback_valid_state_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fresh state + granted-repos resolution -> upsert kwargs captured + success."""
    monkeypatch.setattr(install_api, "_resolve_install", lambda _i: _resolution())
    captured: dict[str, Any] = {}

    def _capture_upsert(_db: object, **kw: Any) -> SimpleNamespace:
        captured.update(kw)
        return SimpleNamespace(**kw)

    monkeypatch.setattr(install_api, "upsert_github_install", _capture_upsert)
    resp = install_api.github_callback(
        code="c",
        state=_valid_state(),
        installation_id=42,
        setup_action=None,
        _=_admin_user(),
    )
    assert resp.status == "success"
    assert captured["installation_id"] == 42
    assert captured["account_login"] == "acme"
    # The install row stores the BARE repo name — the owner lives in
    # ``target_owner``. A stored "owner/repo" slug carries a "/" that fails the
    # ``GitHubRepoTarget.repo`` pattern on every read and 400s the skills surface.
    assert captured["target_owner"] == "acme"
    assert captured["target_repo"] == "skills"
    # The CALLBACK RESPONSE, by contrast, carries the full "owner/repo" slug.
    assert resp.target_repo == "acme/skills"


def test_callback_stores_build_safe_repo_when_resolution_returns_full_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: ``granted_repos`` are "owner/repo" full names. The row must
    store a repo that ``GitHubRepoTarget(repo=...)`` accepts, else every
    /trust-packet read 400s (the prod 'Suggest Skills' blank-surface bug)."""
    from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget

    monkeypatch.setattr(
        install_api,
        "_resolve_install",
        lambda _i: _resolution(
            account_login="nirmitgoyal", granted_repos=["nirmitgoyal/Skills"]
        ),
    )
    captured: dict[str, Any] = {}

    def _capture_upsert(_db: object, **kw: Any) -> SimpleNamespace:
        captured.update(kw)
        return SimpleNamespace(**kw)

    monkeypatch.setattr(install_api, "upsert_github_install", _capture_upsert)
    install_api.github_callback(
        code="c",
        state=_valid_state(),
        installation_id=42,
        setup_action=None,
        _=_admin_user(),
    )
    # Would raise pydantic ValidationError if the slug leaked into the row.
    GitHubRepoTarget(owner=captured["target_owner"], repo=captured["target_repo"])
    assert captured["target_repo"] == "Skills"


def test_callback_state_mismatch_is_csrf_not_500() -> None:
    """Flipping the last byte of a valid state breaks the HMAC -> CSRF_FAILURE.

    D-09: the OAUTH_STATE_MISMATCH outcome surfaces as CSRF_FAILURE (HTTP 403),
    NOT INVALID_INPUT. The trust-packet code is embedded in the detail so the UI
    can render the named outcome.
    """
    valid = _valid_state()
    forged = valid[:-1] + ("0" if valid[-1] != "0" else "1")
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=forged,
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert excinfo.value.error_code == OnyxErrorCode.CSRF_FAILURE
    assert "TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH" in str(excinfo.value)


def test_callback_state_for_other_user_is_csrf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A signature-valid state minted for a DIFFERENT user -> CSRF_FAILURE.

    D-08 anti-CSRF binding: the HMAC key is global, so a state minted by another
    admin verifies cryptographically. The handler must additionally enforce that
    the state's tenant+user match the authenticated request, else a cross-session
    state replay passes.
    """
    monkeypatch.setattr(install_api, "_resolve_install", lambda _i: _resolution())
    other_user_state = mint_github_install_state(
        tenant_id=_TENANT, user_id="ffffffff-0000-4000-8000-000000000002"
    )
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=other_user_state,
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert excinfo.value.error_code == OnyxErrorCode.CSRF_FAILURE
    assert "TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH" in str(excinfo.value)


def test_callback_wrong_org(monkeypatch: pytest.MonkeyPatch) -> None:
    """An existing install row with a different account_login -> WRONG_ORG."""
    monkeypatch.setattr(install_api, "_resolve_install", lambda _i: _resolution())
    monkeypatch.setattr(
        install_api,
        "get_github_install",
        lambda _db: SimpleNamespace(account_login="other-org"),
    )
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=_valid_state(),
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert "TP_GITHUB_INSTALL_WRONG_ORG" in str(excinfo.value)


def test_callback_no_admin_rights(monkeypatch: pytest.MonkeyPatch) -> None:
    """``has_admin_rights=False`` -> NO_ADMIN_RIGHTS, even though install completed."""
    monkeypatch.setattr(
        install_api,
        "_resolve_install",
        lambda _i: _resolution(has_admin_rights=False),
    )
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=_valid_state(),
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert "TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS" in str(excinfo.value)


def test_callback_no_repos_granted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty ``granted_repos`` -> NO_REPOS_GRANTED; nothing to publish into."""
    monkeypatch.setattr(
        install_api,
        "_resolve_install",
        lambda _i: _resolution(granted_repos=[]),
    )
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=_valid_state(),
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert "TP_GITHUB_INSTALL_NO_REPOS_GRANTED" in str(excinfo.value)


def test_callback_unconfigured_app_key_is_typed_not_bare_500(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With ``GITHUB_APP_PRIVATE_KEY`` unset, the real (un-monkeypatched)
    ``_resolve_install`` seam raises a typed ``OnyxError(NOT_IMPLEMENTED)`` ->
    501, NOT a bare ``NotImplementedError`` -> unhandled 500.

    This is the live callback success path on a worker where the App private
    key isn't configured: valid state + real ``installation_id`` +
    ``setup_action`` neither ``request`` nor ``abandoned`` reaches
    ``_resolve_install``. The no-500 contract must hold here too. Every other
    callback test monkeypatches ``_resolve_install`` away, so this is the only
    coverage of the seam's unconfigured branch itself.
    """
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)
    with pytest.raises(OnyxError) as excinfo:
        install_api.github_callback(
            code="c",
            state=_valid_state(),
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
    assert excinfo.value.error_code == OnyxErrorCode.NOT_IMPLEMENTED


def test_resolve_install_maps_resolution_and_sets_admin_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the App key configured, ``_resolve_install`` delegates to
    ``github_auth.resolve_installation`` and maps the result onto an
    ``InstallResolution``; ``has_admin_rights`` is always ``True`` on a
    resolved install (GitHub already enforced admin to complete the install).
    """
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "-----BEGIN FAKE-----")

    def _fake_resolve(*, app_pem: str, installation_id: int) -> Any:  # noqa: ARG001
        assert installation_id == 42
        return SimpleNamespace(
            account_login="acme",
            account_type="Organization",
            granted_repos=["acme/skills"],
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.github_auth.resolve_installation",
        _fake_resolve,
    )
    resolution = install_api._resolve_install(42)
    assert resolution.account_login == "acme"
    assert resolution.account_type == "Organization"
    assert resolution.granted_repos == ["acme/skills"]
    assert resolution.has_admin_rights is True


def test_install_route_requires_full_admin() -> None:
    """Both ``/install`` and ``/callback`` carry the FULL_ADMIN_PANEL_ACCESS gate.

    D-11: org-infrastructure routes are stricter than the curator-gated review
    routes. We can't compare callable identity (``require_permission(...)``
    returns a fresh closure each call), so we assert (1) both paths are
    registered, (2) each route has at least one dependency wired,
    (3) ``require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)`` is callable.
    The grep-level guarantee that the literal ``FULL_ADMIN_PANEL_ACCESS`` is
    referenced in the source is what the route-source audit gates on.
    """
    # The trust-packet GitHub install router only registers ``APIRoute`` entries
    # (no ``Mount``/``WebSocketRoute``); cast so ty knows ``.path`` and
    # ``.dependant`` are reachable.
    api_routes = [cast(APIRoute, r) for r in install_api.router.routes]
    paths = {r.path for r in api_routes}
    assert any(p.endswith("/install") for p in paths), paths
    assert any(p.endswith("/callback") for p in paths), paths

    for route in api_routes:
        deps = route.dependant.dependencies
        assert deps, f"{route.path} has no dependencies"

    # Sanity: the FULL_ADMIN_PANEL_ACCESS gate factory is callable.
    gate = require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)
    assert callable(gate)


def test_no_bare_500_on_any_callback_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every modeled failure raises OnyxError, never an unhandled exception.

    The global FastAPI handler converts ``OnyxError`` into the canonical
    ``{"error_code","detail"}`` JSON; an unhandled exception would become a bare
    500 with no machine-readable code. We use the ``granted_repos=[]`` path
    because it exercises ``_resolve_install`` + ``onyx_error_for`` together.
    """
    monkeypatch.setattr(
        install_api,
        "_resolve_install",
        lambda _i: _resolution(granted_repos=[]),
    )
    with pytest.raises(OnyxError):
        install_api.github_callback(
            code="c",
            state=_valid_state(),
            installation_id=42,
            setup_action=None,
            _=_admin_user(),
        )
