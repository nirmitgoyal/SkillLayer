"""Read-time catalog compose (design 2026-06-20, Approach C — T3/T10/T15).

WHAT-to-suggest is a deterministic floor: every catalog slug for the active
business type(s) appears exactly once. This module reduces that floor against
the mined ``CandidateSkill`` rows and the already-generated skill state to one
``SuggestionRow`` per slug.

Pure logic only — no DB, no LLM, no GitHub. Rows are duck-typed (any object
exposing the ``CandidateSkill`` columns the reduce reads) so the reducer stays
session-free and unit-testable, mirroring ``candidate_projection``.

The reduce is `CATALOG ⟕ candidate_skills` grouped by slug:

- **T3** — the catalog floor is the source of truth for which slugs appear
  (one card per slug); within a slug the strongest valid candidate is picked.
- **T10** — a slug that already produced a generated/published skill is marked
  ``already_generated`` and never re-suggested as a grounded duplicate.
- **T15** — a fill stamped with a superseded ``catalog_version`` (or unstamped)
  is flagged ``stale`` rather than silently reused as a current grounded fill.

The per-slug step is exposed as ``reduce_slug`` so a downstream slug-level
suppression filter (the catalog-dismissal task) can compose around it without
forking the reduce.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from enum import Enum
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict

from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.catalog import CatalogEntry
from onyx.skills.trust_packet.catalog import CatalogSkillKind
from onyx.skills.trust_packet.catalog import is_generatable

# Rank-0 entry candidates that can back a fresh grounded suggestion: a newly
# DETECTED cluster or a re-detected DRIFT_DETECTED one. FAILED (terminal) and
# OPENED (published — routed to already_generated) never ground.
_GROUNDING_ENTRY_STATUSES: frozenset[CandidateSkillStatus] = frozenset(
    {CandidateSkillStatus.DETECTED, CandidateSkillStatus.DRIFT_DETECTED}
)

# In-flight statuses: the slug is already mid-generation (a PR may be open but
# unmerged). It must render as grounding (in-progress), never re-offer Generate.
_IN_FLIGHT_STATUSES: frozenset[CandidateSkillStatus] = frozenset(
    {CandidateSkillStatus.PENDING_GENERATION, CandidateSkillStatus.PENDING_PR}
)


class SuggestionRowState(str, Enum):
    """The compose state of one catalog slug on the reviewer floor.

    Mirrored client-side; the frontend (T13) renders id-less ``skeleton`` /
    ``display_only`` rows without a detail link or generate button.
    """

    GROUNDED = "grounded"  # a current, valid mined candidate backs this slug
    GROUNDING = "grounding"  # the slug is mid-generation (in-flight) — no re-offer
    DISPLAY_ONLY = "display_only"  # action skill — spec-only, never generatable
    SKELETON = "skeleton"  # catalog floor entry with no (valid) evidence yet
    STALE = "stale"  # only stale-/wrong-catalog-version fills exist (T15)
    ALREADY_GENERATED = "already_generated"  # already a generated skill (T10)


class SuggestionRow(BaseModel):
    """One composed card on the reviewer floor — one per catalog slug."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str
    title: str
    kind: CatalogSkillKind
    summary: str
    state: SuggestionRowState
    is_generatable: bool
    # None for id-less rows (skeleton / display_only / pure-catalog already_*).
    candidate_id: str | None = None
    confidence: float | None = None
    evidence_count: int = 0


class SuggestionFloor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rows: tuple[SuggestionRow, ...]
    catalog_version: str
    # Catalog slugs the reviewer has hidden (T14), in catalog order. Excluded
    # from ``rows``; surfaced so the frontend can render "Hidden (N) · Show all"
    # with per-slug unhide (T23).
    hidden_slugs: tuple[str, ...] = ()
    # Tenant has at least one Slack connector row. Endpoint-level tenant state
    # (discovery mines Slack evidence only, so the floor gates "Suggest Skills"
    # on it); compose_suggestion_floor never sets it. Defaults True: fail-open.
    slack_connected: bool = True


def _evidence_count(row: Any) -> int:
    return len(row.evidence_refs or [])


def _row_catalog_version(row: Any) -> str | None:
    payload = row.candidate_payload or {}
    version = payload.get("catalog_version")
    return version if isinstance(version, str) else None


def _strength_key(row: Any) -> tuple[float, int, Any]:
    """Pick-max ordering: confidence, then evidence breadth, then recency."""
    return (row.confidence, _evidence_count(row), row.detected_at)


def reduce_slug(
    entry: CatalogEntry,
    rows: list[Any],
    *,
    generated_slugs: frozenset[str],
    catalog_version: str,
) -> SuggestionRow:
    """Reduce one catalog entry plus its (already slug-matched, non-dismissed)
    candidate rows to a single ``SuggestionRow``.

    Precedence: already-generated (T10) > action spec-only > in-flight grounding
    > current grounded (pick-max, T3) > stale-version only (T15) > skeleton.
    """

    def _row(
        state: SuggestionRowState,
        *,
        candidate_id: str | None = None,
        confidence: float | None = None,
        evidence_count: int = 0,
    ) -> SuggestionRow:
        return SuggestionRow(
            slug=entry.slug,
            title=entry.title,
            kind=entry.kind,
            summary=entry.summary,
            state=state,
            is_generatable=is_generatable(entry),
            candidate_id=candidate_id,
            confidence=confidence,
            evidence_count=evidence_count,
        )

    statuses = {CandidateSkillStatus(row.status) for row in rows}

    # T10 — already generated by slug (explicit generated-skill state OR an
    # OPENED candidate). Reconcile to one card; never a grounded duplicate.
    if entry.slug in generated_slugs or CandidateSkillStatus.OPENED in statuses:
        opened = [
            row
            for row in rows
            if CandidateSkillStatus(row.status) is CandidateSkillStatus.OPENED
        ]
        candidate_id = str(opened[0].id) if opened else None
        return _row(SuggestionRowState.ALREADY_GENERATED, candidate_id=candidate_id)

    # Action skills are spec-only (DR7/C5) — they never ground or generate.
    if entry.kind is CatalogSkillKind.ACTION:
        return _row(SuggestionRowState.DISPLAY_ONLY)

    # In-flight: the slug is already mid-generation — surface it as grounding so
    # the floor never re-offers Generate on a slug that is already generating.
    in_flight = [
        row for row in rows if CandidateSkillStatus(row.status) in _IN_FLIGHT_STATUSES
    ]
    if in_flight:
        best = max(in_flight, key=_strength_key)
        return _row(
            SuggestionRowState.GROUNDING,
            candidate_id=str(best.id),
            confidence=best.confidence,
            evidence_count=_evidence_count(best),
        )

    groundable = [
        row
        for row in rows
        if CandidateSkillStatus(row.status) in _GROUNDING_ENTRY_STATUSES
    ]
    current = [
        row for row in groundable if _row_catalog_version(row) == catalog_version
    ]
    if current:
        best = max(current, key=_strength_key)
        return _row(
            SuggestionRowState.GROUNDED,
            candidate_id=str(best.id),
            confidence=best.confidence,
            evidence_count=_evidence_count(best),
        )

    # T15 — only superseded/unstamped fills remain: flag stale, don't reuse.
    if groundable:
        best = max(groundable, key=_strength_key)
        return _row(
            SuggestionRowState.STALE,
            candidate_id=str(best.id),
            confidence=best.confidence,
            evidence_count=_evidence_count(best),
        )

    return _row(SuggestionRowState.SKELETON)


def compose_suggestion_floor(
    *,
    catalog_entries: tuple[CatalogEntry, ...],
    candidate_rows: Iterable[Any],
    generated_slugs: frozenset[str],
    catalog_version: str,
    suppressed_slugs: frozenset[str] = frozenset(),
) -> SuggestionFloor:
    """Compose the reviewer floor: one ``SuggestionRow`` per catalog slug, in
    catalog order. ``candidate_rows`` are the non-dismissed mined rows; dismissed
    rows must be excluded by the caller (the DB read filters them).

    ``suppressed_slugs`` are reviewer-hidden catalog slugs (T14): excluded from
    ``rows`` and reported in ``hidden_slugs`` (catalog order) so the floor can
    offer "Hidden (N) · Show all" with per-slug unhide."""
    rows_by_slug: dict[str, list[Any]] = defaultdict(list)
    for row in candidate_rows:
        if getattr(row, "dismissed_at", None) is not None:
            continue
        rows_by_slug[row.skill_slug].append(row)

    visible: list[SuggestionRow] = []
    hidden: list[str] = []
    for entry in catalog_entries:
        if entry.slug in suppressed_slugs:
            hidden.append(entry.slug)
            continue
        visible.append(
            reduce_slug(
                entry,
                rows_by_slug.get(entry.slug, []),
                generated_slugs=generated_slugs,
                catalog_version=catalog_version,
            )
        )
    return SuggestionFloor(
        rows=tuple(visible),
        catalog_version=catalog_version,
        hidden_slugs=tuple(hidden),
    )
