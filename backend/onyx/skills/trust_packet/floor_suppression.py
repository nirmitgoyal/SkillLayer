"""Per-tenant "Suggest Skills" floor slug suppression (design 2026-06-20 — T14).

A reviewer can hide a catalog slug they don't want on the floor (e.g. a skeleton
the workspace will never ground). The hidden set is per-tenant and reversible —
"Hidden (N) · Show all" with per-slug unhide (T23). It is stored in the
tenant-scoped KVStore, so no explicit ``tenant_id`` is needed.

This is *floor-level* suppression keyed by catalog slug, distinct from candidate
dismissal (which marks a specific mined ``CandidateSkill`` row ``dismissed_at``).
A skeleton slug has no candidate row to dismiss, so it needs this slug-level set
to stay hidden across renders. The compose reducer takes the hidden set and
partitions its output into visible rows + hidden slug names.

Stored shape is a plain ``list[str]`` of slugs; reads coerce to a frozenset and
drop any non-string member defensively.
"""

from __future__ import annotations

from typing import cast

from onyx.configs.constants import KV_TRUST_PACKET_HIDDEN_SLUGS_KEY
from onyx.key_value_store.factory import get_kv_store
from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.utils.special_types import JSON_ro


def _coerce(raw_values: object) -> frozenset[str]:
    if not isinstance(raw_values, list):
        return frozenset()
    return frozenset(value for value in raw_values if isinstance(value, str))


def get_hidden_slugs() -> frozenset[str]:
    """The current tenant's hidden floor slugs; empty when none hidden."""
    try:
        stored = get_kv_store().load(KV_TRUST_PACKET_HIDDEN_SLUGS_KEY)
    except KvKeyNotFoundError:
        return frozenset()
    return _coerce(stored)


def _store(slugs: frozenset[str]) -> None:
    # Persist in sorted order so the stored value is stable/diffable.
    get_kv_store().store(KV_TRUST_PACKET_HIDDEN_SLUGS_KEY, cast(JSON_ro, sorted(slugs)))


def hide_slug(slug: str) -> frozenset[str]:
    """Add ``slug`` to the hidden set and return the updated set. Idempotent."""
    updated = get_hidden_slugs() | {slug}
    _store(updated)
    return updated


def unhide_slug(slug: str) -> frozenset[str]:
    """Remove ``slug`` from the hidden set and return the updated set. Idempotent
    (unhiding a slug that was never hidden is a no-op)."""
    updated = get_hidden_slugs() - {slug}
    _store(updated)
    return updated
