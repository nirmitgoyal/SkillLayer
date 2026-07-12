from __future__ import annotations

import pytest

from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.skills.trust_packet import floor_suppression
from onyx.skills.trust_packet.floor_suppression import get_hidden_slugs
from onyx.skills.trust_packet.floor_suppression import hide_slug
from onyx.skills.trust_packet.floor_suppression import unhide_slug


class _FakeKvStore:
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
    monkeypatch.setattr(floor_suppression, "get_kv_store", lambda: store)
    return store


def test_unset_returns_empty() -> None:
    assert get_hidden_slugs() == frozenset()


def test_hide_then_get() -> None:
    assert hide_slug("refund_eligibility") == frozenset({"refund_eligibility"})
    assert get_hidden_slugs() == frozenset({"refund_eligibility"})


def test_hide_is_idempotent() -> None:
    hide_slug("a")
    assert hide_slug("a") == frozenset({"a"})


def test_hide_accumulates() -> None:
    hide_slug("a")
    assert hide_slug("b") == frozenset({"a", "b"})


def test_unhide_removes() -> None:
    hide_slug("a")
    hide_slug("b")
    assert unhide_slug("a") == frozenset({"b"})
    assert get_hidden_slugs() == frozenset({"b"})


def test_unhide_unknown_is_noop() -> None:
    hide_slug("a")
    assert unhide_slug("never_hidden") == frozenset({"a"})


def test_get_drops_non_string_members(fake_kv: _FakeKvStore) -> None:
    fake_kv.store("trust_packet_hidden_slugs", ["a", 7, None, "b"])
    assert get_hidden_slugs() == frozenset({"a", "b"})
