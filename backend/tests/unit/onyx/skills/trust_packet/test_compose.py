"""Read-time catalog compose (T3/T10/T15).

Pure-function tests for ``compose_suggestion_floor``: the deterministic floor
(one card per catalog slug), the per-slug pick-max reduce, reconciliation
against already-generated skills (T10), and stale catalog-version handling
(T15). No DB — rows are duck-typed like ``CandidateSkill``.
"""

from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from typing import Any

from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.catalog import CatalogEntry
from onyx.skills.trust_packet.catalog import CatalogSkillKind
from onyx.skills.trust_packet.compose import compose_suggestion_floor
from onyx.skills.trust_packet.compose import SuggestionRowState

_VERSION = "2026-06-20-v1"
_NOW = datetime.datetime(2026, 6, 21, 12, 0, tzinfo=datetime.timezone.utc)


def _decision(slug: str) -> CatalogEntry:
    return CatalogEntry(
        slug=slug,
        title=slug.replace("_", " ").title(),
        kind=CatalogSkillKind.DECISION,
        summary=f"Decide {slug}?",
        structure_reference_slug=slug,
    )


def _action(slug: str) -> CatalogEntry:
    return CatalogEntry(
        slug=slug,
        title=slug.replace("_", " ").title(),
        kind=CatalogSkillKind.ACTION,
        summary=f"Do {slug}.",
        structure_reference_slug=slug,
    )


def _row(
    *,
    slug: str,
    status: CandidateSkillStatus = CandidateSkillStatus.DETECTED,
    confidence: float = 0.5,
    evidence_count: int = 2,
    catalog_version: str | None = _VERSION,
    dismissed: bool = False,
    detected_at: datetime.datetime = _NOW,
) -> SimpleNamespace:
    payload: dict[str, Any] = {}
    if catalog_version is not None:
        payload["catalog_version"] = catalog_version
    return SimpleNamespace(
        id=uuid.uuid4(),
        skill_slug=slug,
        title=slug,
        status=status.value,
        confidence=confidence,
        evidence_refs=[{"document_id": f"d{i}"} for i in range(evidence_count)],
        candidate_payload=payload,
        detected_at=detected_at,
        dismissed_at=_NOW if dismissed else None,
    )


def _floor(
    entries: tuple[CatalogEntry, ...],
    rows: list[SimpleNamespace],
    *,
    generated_slugs: frozenset[str] = frozenset(),
    suppressed_slugs: frozenset[str] = frozenset(),
):
    return compose_suggestion_floor(
        catalog_entries=entries,
        candidate_rows=rows,
        generated_slugs=generated_slugs,
        catalog_version=_VERSION,
        suppressed_slugs=suppressed_slugs,
    )


def _by_slug(floor: Any) -> dict[str, Any]:
    return {row.slug: row for row in floor.rows}


def test_floor_renders_every_catalog_slug_as_skeleton_with_no_evidence() -> None:
    entries = (_decision("refund_eligibility"), _decision("warranty_coverage"))
    floor = _floor(entries, [])
    assert [row.slug for row in floor.rows] == [
        "refund_eligibility",
        "warranty_coverage",
    ]
    assert all(row.state is SuggestionRowState.SKELETON for row in floor.rows)
    assert all(row.candidate_id is None for row in floor.rows)
    assert floor.catalog_version == _VERSION


def test_action_entries_render_display_only() -> None:
    floor = _floor((_action("execute_refund"),), [])
    row = floor.rows[0]
    assert row.state is SuggestionRowState.DISPLAY_ONLY
    assert row.is_generatable is False


def test_grounded_when_a_valid_candidate_exists() -> None:
    rows = [_row(slug="refund_eligibility", confidence=0.81)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    row = floor.rows[0]
    assert row.state is SuggestionRowState.GROUNDED
    assert row.candidate_id == str(rows[0].id)
    assert row.confidence == 0.81


def test_pick_max_across_same_slug_rows() -> None:
    weak = _row(slug="refund_eligibility", confidence=0.30)
    strong = _row(slug="refund_eligibility", confidence=0.90)
    floor = _floor((_decision("refund_eligibility"),), [weak, strong])
    assert len(floor.rows) == 1
    row = floor.rows[0]
    assert row.state is SuggestionRowState.GROUNDED
    assert row.candidate_id == str(strong.id)


def test_one_card_per_slug_even_with_many_rows() -> None:
    rows = [_row(slug="refund_eligibility", confidence=c) for c in (0.1, 0.5, 0.9)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert len(floor.rows) == 1


def test_already_generated_slug_is_not_re_suggested() -> None:
    # T10: a slug that already produced a generated skill shows "already
    # generated", never a second grounded suggestion — even with a live row.
    rows = [_row(slug="refund_eligibility", confidence=0.9)]
    floor = _floor(
        (_decision("refund_eligibility"),),
        rows,
        generated_slugs=frozenset({"refund_eligibility"}),
    )
    assert len(floor.rows) == 1
    assert floor.rows[0].state is SuggestionRowState.ALREADY_GENERATED


def test_opened_candidate_marks_already_generated() -> None:
    # T10: an OPENED candidate row IS a generated/published skill by slug.
    rows = [_row(slug="refund_eligibility", status=CandidateSkillStatus.OPENED)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.ALREADY_GENERATED


def test_stale_catalog_version_is_flagged_not_reused() -> None:
    # T15: a fill stamped with a superseded catalog_version must not pass as
    # grounded; it is surfaced as STALE instead.
    rows = [_row(slug="refund_eligibility", catalog_version="2026-01-01-v0")]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.STALE


def test_unstamped_legacy_row_is_treated_as_stale() -> None:
    # T15: a row with no catalog_version stamp (legacy / open-ended mining) is
    # not silently reused as a current grounded fill.
    rows = [_row(slug="refund_eligibility", catalog_version=None)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.STALE


def test_fresh_row_wins_over_stale_sibling() -> None:
    stale = _row(slug="refund_eligibility", catalog_version="old", confidence=0.99)
    fresh = _row(slug="refund_eligibility", catalog_version=_VERSION, confidence=0.20)
    floor = _floor((_decision("refund_eligibility"),), [stale, fresh])
    row = floor.rows[0]
    assert row.state is SuggestionRowState.GROUNDED
    assert row.candidate_id == str(fresh.id)


def test_in_flight_candidate_renders_grounding_not_grounded() -> None:
    # A slug mid-generation must not read as a fresh grounded suggestion (which
    # would re-offer "Generate") — it is in-progress.
    rows = [
        _row(slug="refund_eligibility", status=CandidateSkillStatus.PENDING_GENERATION)
    ]
    floor = _floor((_decision("refund_eligibility"),), rows)
    row = floor.rows[0]
    assert row.state is SuggestionRowState.GROUNDING
    assert row.candidate_id == str(rows[0].id)


def test_pending_pr_renders_grounding() -> None:
    rows = [_row(slug="refund_eligibility", status=CandidateSkillStatus.PENDING_PR)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.GROUNDING


def test_in_flight_takes_precedence_over_a_sibling_detected_row() -> None:
    in_flight = _row(
        slug="refund_eligibility", status=CandidateSkillStatus.PENDING_GENERATION
    )
    fresh = _row(slug="refund_eligibility", confidence=0.99)
    floor = _floor((_decision("refund_eligibility"),), [fresh, in_flight])
    assert floor.rows[0].state is SuggestionRowState.GROUNDING


def test_drift_detected_grounds_like_detected() -> None:
    rows = [_row(slug="refund_eligibility", status=CandidateSkillStatus.DRIFT_DETECTED)]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.GROUNDED


def test_failed_and_dismissed_rows_do_not_ground_a_slug() -> None:
    rows = [
        _row(slug="refund_eligibility", status=CandidateSkillStatus.FAILED),
        _row(slug="refund_eligibility", dismissed=True),
    ]
    floor = _floor((_decision("refund_eligibility"),), rows)
    assert floor.rows[0].state is SuggestionRowState.SKELETON
    assert floor.rows[0].candidate_id is None


def test_suppressed_slug_is_hidden_not_in_rows() -> None:
    # T14: a hidden catalog slug is excluded from rows and reported in
    # hidden_slugs (catalog order) for "Hidden (N) · Show all".
    entries = (
        _decision("refund_eligibility"),
        _decision("warranty_coverage"),
        _decision("order_status_lookup"),
    )
    floor = _floor(entries, [], suppressed_slugs=frozenset({"warranty_coverage"}))
    assert [row.slug for row in floor.rows] == [
        "refund_eligibility",
        "order_status_lookup",
    ]
    assert floor.hidden_slugs == ("warranty_coverage",)


def test_no_suppression_yields_empty_hidden() -> None:
    entries = (_decision("refund_eligibility"),)
    floor = _floor(entries, [])
    assert floor.hidden_slugs == ()
    assert [row.slug for row in floor.rows] == ["refund_eligibility"]


def test_suppressing_a_grounded_slug_still_hides_it() -> None:
    # Suppression wins over evidence: even a slug with a grounding candidate is
    # hidden when the reviewer hid it.
    entries = (_decision("refund_eligibility"), _decision("warranty_coverage"))
    rows = [_row(slug="refund_eligibility")]
    floor = _floor(entries, rows, suppressed_slugs=frozenset({"refund_eligibility"}))
    assert [row.slug for row in floor.rows] == ["warranty_coverage"]
    assert floor.hidden_slugs == ("refund_eligibility",)
