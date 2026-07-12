import pytest

from onyx.configs.constants import AuthType
from onyx.server.manage import get_state


@pytest.fixture(autouse=True)
def reset_auth_type_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_state, "_has_users_cached_at", None)
    monkeypatch.setattr(get_state, "_has_users_lock", None)
    monkeypatch.setattr(get_state, "AUTH_TYPE", AuthType.BASIC)
    monkeypatch.setattr(get_state, "user_needs_to_be_verified", lambda: False)
    monkeypatch.setattr(get_state, "anonymous_user_enabled", lambda: False)


@pytest.mark.asyncio
async def test_get_auth_type_caches_positive_has_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    async def fake_get_user_count() -> int:
        nonlocal calls
        calls += 1
        return 1

    monkeypatch.setattr(get_state, "get_user_count", fake_get_user_count)

    first_response = await get_state.get_auth_type()
    second_response = await get_state.get_auth_type()

    assert first_response.has_users is True
    assert second_response.has_users is True
    assert calls == 1


@pytest.mark.asyncio
async def test_get_auth_type_does_not_cache_zero_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = iter([0, 1])
    calls = 0

    async def fake_get_user_count() -> int:
        nonlocal calls
        calls += 1
        return next(counts)

    monkeypatch.setattr(get_state, "get_user_count", fake_get_user_count)

    first_response = await get_state.get_auth_type()
    second_response = await get_state.get_auth_type()

    assert first_response.has_users is False
    assert second_response.has_users is True
    assert calls == 2


@pytest.mark.asyncio
async def test_get_auth_type_refreshes_after_ttl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    async def fake_get_user_count() -> int:
        nonlocal calls
        calls += 1
        return 1

    monkeypatch.setattr(get_state, "get_user_count", fake_get_user_count)
    monkeypatch.setattr(get_state, "_HAS_USERS_CACHE_TTL_SECONDS", 0)

    first_response = await get_state.get_auth_type()
    second_response = await get_state.get_auth_type()

    assert first_response.has_users is True
    assert second_response.has_users is True
    assert calls == 2


@pytest.mark.asyncio
async def test_get_auth_type_cloud_skips_user_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_get_user_count() -> int:
        raise AssertionError("cloud auth must not count users")

    monkeypatch.setattr(get_state, "AUTH_TYPE", AuthType.CLOUD)
    monkeypatch.setattr(get_state, "get_user_count", fake_get_user_count)

    response = await get_state.get_auth_type()

    assert response.auth_type == AuthType.CLOUD
    assert response.has_users is True
