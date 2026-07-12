from __future__ import annotations

from typing import Any

from onyx.auth.schemas import UserRole
from onyx.db.users import get_detection_actor_user


class _FakeScalarResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def first(self) -> Any:
        return self._value


class _FakeSession:
    """Returns queued results in order for successive .scalars() calls."""

    def __init__(self, results: list[Any]) -> None:
        self._results = list(results)
        self.queries: list[Any] = []

    def scalars(self, stmt: Any) -> _FakeScalarResult:
        self.queries.append(stmt)
        return _FakeScalarResult(self._results.pop(0))


def test_prefers_admin_over_global_curator() -> None:
    admin = object()
    session = _FakeSession([admin])  # first query (ADMIN) returns a user
    assert get_detection_actor_user(session) is admin  # ty: ignore[invalid-argument-type]
    assert len(session.queries) == 1  # short-circuits on ADMIN


def test_falls_back_to_global_curator() -> None:
    curator = object()
    session = _FakeSession([None, curator])  # ADMIN empty, GLOBAL_CURATOR hit
    assert get_detection_actor_user(session) is curator  # ty: ignore[invalid-argument-type]
    assert len(session.queries) == 2


def test_returns_none_when_no_eligible_actor() -> None:
    session = _FakeSession([None, None])
    assert get_detection_actor_user(session) is None  # ty: ignore[invalid-argument-type]


def test_roles_constant_exists() -> None:
    assert UserRole.ADMIN and UserRole.GLOBAL_CURATOR


def test_excludes_api_key_and_placeholder_users() -> None:
    from onyx.configs.constants import ANONYMOUS_USER_EMAIL
    from onyx.configs.constants import DANSWER_API_KEY_DUMMY_EMAIL_DOMAIN
    from onyx.configs.constants import NO_AUTH_PLACEHOLDER_USER_EMAIL

    session = _FakeSession([None, None])
    get_detection_actor_user(session)  # ty: ignore[invalid-argument-type]
    sql = str(session.queries[0].compile(compile_kwargs={"literal_binds": True}))
    assert DANSWER_API_KEY_DUMMY_EMAIL_DOMAIN in sql
    assert ANONYMOUS_USER_EMAIL in sql
    assert NO_AUTH_PLACEHOLDER_USER_EMAIL in sql
