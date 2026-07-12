from __future__ import annotations

import pytest

from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.skills.trust_packet import business_type_store
from onyx.skills.trust_packet.business_type_store import get_business_types
from onyx.skills.trust_packet.business_type_store import is_business_type_set
from onyx.skills.trust_packet.business_type_store import set_business_types
from onyx.skills.trust_packet.catalog import BusinessType


class _FakeKvStore:
    """In-memory KV double; raises KvKeyNotFoundError when a key is unset, like
    the real PgRedisKVStore."""

    def __init__(self) -> None:
        self._data: dict[str, object] = {}

    def load(self, key: str, refresh_cache: bool = False) -> object:  # noqa: ARG002
        if key not in self._data:
            raise KvKeyNotFoundError()
        return self._data[key]

    def store(self, key: str, val: object, encrypt: bool = False) -> None:  # noqa: ARG002
        self._data[key] = val


@pytest.fixture(autouse=True)
def fake_kv(monkeypatch: pytest.MonkeyPatch) -> _FakeKvStore:
    store = _FakeKvStore()
    monkeypatch.setattr(business_type_store, "get_kv_store", lambda: store)
    return store


def test_unset_returns_empty_and_not_set() -> None:
    assert get_business_types() == ()
    assert is_business_type_set() is False


def test_set_then_get_roundtrips() -> None:
    stored = set_business_types([BusinessType.ECOMMERCE, BusinessType.SAAS])
    assert stored == (BusinessType.ECOMMERCE, BusinessType.SAAS)
    assert get_business_types() == (BusinessType.ECOMMERCE, BusinessType.SAAS)
    assert is_business_type_set() is True


def test_set_dedupes_preserving_order() -> None:
    stored = set_business_types(
        [BusinessType.SAAS, BusinessType.ECOMMERCE, BusinessType.SAAS]
    )
    assert stored == (BusinessType.SAAS, BusinessType.ECOMMERCE)


def test_set_empty_clears_selection() -> None:
    set_business_types([BusinessType.ECOMMERCE])
    assert is_business_type_set() is True
    assert set_business_types([]) == ()
    assert get_business_types() == ()
    assert is_business_type_set() is False


def test_get_drops_unknown_stored_members(fake_kv: _FakeKvStore) -> None:
    # A catalog can drop a vertical between releases, leaving a stale stored
    # value — that must be dropped, never crash the reader.
    fake_kv.store("trust_packet_business_types", ["ecommerce", "telco", "saas"])
    assert get_business_types() == (BusinessType.ECOMMERCE, BusinessType.SAAS)


def test_get_tolerates_malformed_payload(fake_kv: _FakeKvStore) -> None:
    fake_kv.store("trust_packet_business_types", {"not": "a list"})
    assert get_business_types() == ()
