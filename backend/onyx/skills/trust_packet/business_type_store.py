"""Per-tenant "Suggest Skills" vertical selection (design 2026-06-20 — T6).

The selected business type(s) are the single source of truth for *which*
catalog the floor and the beat-detection path operate on. They are persisted in
the KVStore, which is already tenant-scoped (``PgRedisKVStore`` keys off the
current tenant context), so this module needs no explicit ``tenant_id`` — the
selection a reader sees is always the current tenant's.

Stored shape is a plain ``list[str]`` of ``BusinessType`` values. Reads coerce
back to the enum and drop any member that is no longer a known vertical (a
catalog can shrink between releases) so a stale stored value never crashes a
reader. Writes dedupe while preserving order (multi-select union — decision 6),
so the persisted selection mirrors ``catalog_for`` selection semantics.

Consumers: the picker GET/PUT endpoints (T20), the read-time floor fallback when
no explicit vertical is passed (T3), and the beat path that skips detection when
the selection is unset (T12).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from onyx.configs.constants import KV_TRUST_PACKET_BUSINESS_TYPES_KEY
from onyx.key_value_store.factory import get_kv_store
from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.utils.special_types import JSON_ro


def _coerce(raw_values: object) -> tuple[BusinessType, ...]:
    """Coerce a stored value into a deduped tuple of known ``BusinessType``s.

    Unknown / malformed members are dropped (not fatal): a catalog can drop a
    vertical between releases, leaving a stale value behind, and that must never
    crash the floor or the beat path."""
    if not isinstance(raw_values, list):
        return ()
    seen: set[BusinessType] = set()
    resolved: list[BusinessType] = []
    for raw in raw_values:
        try:
            business_type = BusinessType(raw)
        except ValueError:
            continue
        if business_type in seen:
            continue
        seen.add(business_type)
        resolved.append(business_type)
    return tuple(resolved)


def get_business_types() -> tuple[BusinessType, ...]:
    """The current tenant's selected vertical(s); empty tuple when unset."""
    try:
        stored = get_kv_store().load(KV_TRUST_PACKET_BUSINESS_TYPES_KEY)
    except KvKeyNotFoundError:
        return ()
    return _coerce(stored)


def is_business_type_set() -> bool:
    """True when the current tenant has selected at least one vertical. The beat
    path uses this to skip detection (T12) rather than fall to a legacy sweep."""
    return len(get_business_types()) > 0


def set_business_types(
    business_types: Sequence[BusinessType],
) -> tuple[BusinessType, ...]:
    """Persist the tenant's vertical selection as the deduped, order-preserving
    union and return what was stored. An empty selection is a valid write (it
    clears the selection, which re-blocks the beat path)."""
    seen: set[BusinessType] = set()
    resolved: list[BusinessType] = []
    for business_type in business_types:
        if business_type in seen:
            continue
        seen.add(business_type)
        resolved.append(business_type)
    get_kv_store().store(
        KV_TRUST_PACKET_BUSINESS_TYPES_KEY,
        cast(JSON_ro, [business_type.value for business_type in resolved]),
    )
    return tuple(resolved)
