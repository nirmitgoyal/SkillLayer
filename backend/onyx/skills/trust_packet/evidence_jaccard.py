"""Pure Jaccard evidence-overlap helpers for Phase 18 drift dedup.

Evidence identity is the per-message ``content_hash`` carried on every
``SlackSkillDiscoveryEvidenceRef``. No DB, no LLM, no I/O.
"""

from __future__ import annotations

from collections.abc import Iterable
from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any


def evidence_content_hashes(
    evidence_refs: Iterable[Mapping[str, Any]],
) -> set[str]:
    """Set of ``content_hash`` values across evidence-ref dicts.

    Accepts the JSONB shape persisted on ``candidate_skills.evidence_refs`` and
    the ``model_dump(mode="json")`` of ``SlackSkillDiscoveryEvidenceRef``. Refs
    without a truthy ``content_hash`` are skipped.
    """
    hashes: set[str] = set()
    for ref in evidence_refs:
        content_hash = ref.get("content_hash")
        if isinstance(content_hash, str) and content_hash:
            hashes.add(content_hash)
    return hashes


def jaccard_overlap(left: set[str], right: set[str]) -> float:
    """Jaccard similarity |A∩B| / |A∪B|. Two empty sets return 0.0 (no
    meaningful overlap), never a divide-by-zero."""
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def is_material_drift(
    *,
    new_hashes: set[str],
    published_hashes: set[str],
    open_drift_hash_sets: Sequence[set[str]],
    threshold: float,
) -> bool:
    """A re-detected cluster is material drift iff its evidence is **strictly
    below** ``threshold`` Jaccard against the published skill AND against every
    already-open drift candidate for that skill.

    Empty new evidence is never drift (nothing to ground a new PR on).

    Empty published evidence is *indeterminate*, not drift: legacy rows or a
    shape mismatch can yield no published hashes, and a 0.0 Jaccard against an
    empty set would otherwise classify unchanged evidence as drift on every
    cycle (a spurious daily drift PR). Treat it as non-drift.
    """
    if not new_hashes:
        return False
    if not published_hashes:
        return False
    if jaccard_overlap(new_hashes, published_hashes) >= threshold:
        return False
    for drift_hashes in open_drift_hash_sets:
        if jaccard_overlap(new_hashes, drift_hashes) >= threshold:
            return False
    return True
