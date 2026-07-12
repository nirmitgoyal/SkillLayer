"""Read-time compose endpoint (T3/T10/T15): GET /trust-packet/suggestions.

The route resolves the catalog floor for the requested business type(s), reads
the non-dismissed candidate rows and the already-generated skill state, and
composes one ``SuggestionRow`` per slug. DB helpers are monkeypatched; the deep
reduce precedence is covered by the pure ``test_compose`` suite.
"""

from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from typing import cast

from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.catalog import catalog_for
from onyx.skills.trust_packet.catalog import CATALOG_VERSION
from onyx.skills.trust_packet.compose import SuggestionRowState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus

_NOW = datetime.datetime(2026, 6, 21, 12, 0, tzinfo=datetime.timezone.utc)
_USER = cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4()))


def _candidate_row(
    *,
    slug: str,
    status: CandidateSkillStatus = CandidateSkillStatus.DETECTED,
    catalog_version: str | None = CATALOG_VERSION,
) -> SimpleNamespace:
    payload: dict[str, str] = {}
    if catalog_version is not None:
        payload["catalog_version"] = catalog_version
    return SimpleNamespace(
        id=uuid.uuid4(),
        skill_slug=slug,
        title=slug,
        status=status.value,
        confidence=0.7,
        evidence_refs=[{"document_id": "d1"}],
        candidate_payload=payload,
        detected_at=_NOW,
        dismissed_at=None,
    )


def _wire(
    monkeypatch,  # noqa: ANN001
    *,
    candidates: list[SimpleNamespace],
    runs: list[SimpleNamespace],
    cache: list[SimpleNamespace],
    stored_business_types: tuple[BusinessType, ...] = (),
    hidden_slugs: frozenset[str] = frozenset(),
    slack_connectors: list[SimpleNamespace] | None = None,
) -> None:
    monkeypatch.setattr(
        tp_api,
        "list_all_candidate_skills",
        lambda _db, *, include_dismissed: candidates,  # noqa: ARG005
    )
    monkeypatch.setattr(tp_api, "list_latest_generation_runs", lambda _db: runs)
    monkeypatch.setattr(
        tp_api, "list_latest_projection_cache_entries", lambda _db: cache
    )
    # The floor falls back to the persisted selection (T6) when no business_types
    # query is passed, and reads the hidden-slug set (T14); stub both so unit
    # tests stay KVStore-free.
    monkeypatch.setattr(tp_api, "get_business_types", lambda: stored_business_types)
    monkeypatch.setattr(tp_api, "get_hidden_slugs", lambda: hidden_slugs)
    # The endpoint gates "Suggest Skills" on a Slack connector row existing;
    # stub the connector lookup so unit tests stay DB-free.
    monkeypatch.setattr(
        tp_api,
        "fetch_connectors",
        lambda _db, *, sources: list(slack_connectors or []),  # noqa: ARG005
    )


def _suggestions(business_types: list[BusinessType]):
    return tp_api.list_trust_packet_suggestions(
        business_types=business_types,
        db_session=cast(Session, SimpleNamespace()),
        _=_USER,
    )


def test_floor_returns_one_row_per_catalog_slug(monkeypatch) -> None:  # noqa: ANN001
    _wire(monkeypatch, candidates=[], runs=[], cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    expected = catalog_for((BusinessType.ECOMMERCE,))
    assert [row.slug for row in floor.rows] == [entry.slug for entry in expected]
    assert floor.catalog_version == CATALOG_VERSION


def test_empty_business_types_yields_empty_floor(monkeypatch) -> None:  # noqa: ANN001
    _wire(monkeypatch, candidates=[], runs=[], cache=[])
    floor = _suggestions([])
    assert floor.rows == ()


def test_empty_query_falls_back_to_stored_selection(monkeypatch) -> None:  # noqa: ANN001
    # T6: no explicit business_types -> use the tenant's persisted selection so
    # the floor agrees with the beat path.
    _wire(
        monkeypatch,
        candidates=[],
        runs=[],
        cache=[],
        stored_business_types=(BusinessType.ECOMMERCE,),
    )
    floor = _suggestions([])
    expected = catalog_for((BusinessType.ECOMMERCE,))
    assert [row.slug for row in floor.rows] == [entry.slug for entry in expected]


def test_explicit_query_overrides_stored_selection(monkeypatch) -> None:  # noqa: ANN001
    # An explicit picker selection wins over the stored fallback.
    _wire(
        monkeypatch,
        candidates=[],
        runs=[],
        cache=[],
        stored_business_types=(BusinessType.SAAS,),
    )
    floor = _suggestions([BusinessType.ECOMMERCE])
    expected = catalog_for((BusinessType.ECOMMERCE,))
    assert [row.slug for row in floor.rows] == [entry.slug for entry in expected]


def test_grounds_a_slug_from_a_current_candidate(monkeypatch) -> None:  # noqa: ANN001
    rows = [_candidate_row(slug="refund_eligibility")]
    _wire(monkeypatch, candidates=rows, runs=[], cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    by_slug = {row.slug: row for row in floor.rows}
    assert by_slug["refund_eligibility"].state is SuggestionRowState.GROUNDED


def test_succeeded_generation_run_marks_already_generated(
    monkeypatch,  # noqa: ANN001
) -> None:
    # T10: a slug already generated (a SUCCEEDED run) is reconciled, never a
    # duplicate grounded suggestion — even with a live candidate row.
    rows = [_candidate_row(slug="refund_eligibility")]
    runs = [
        SimpleNamespace(
            skill_slug="refund_eligibility",
            status=TrustPacketGenerationStatus.SUCCEEDED.value,
        )
    ]
    _wire(monkeypatch, candidates=rows, runs=runs, cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    by_slug = {row.slug: row for row in floor.rows}
    assert by_slug["refund_eligibility"].state is SuggestionRowState.ALREADY_GENERATED


def test_in_progress_run_does_not_mark_already_generated(
    monkeypatch,  # noqa: ANN001
) -> None:
    # Only a generated (SUCCEEDED) run reconciles; an in-flight run must not
    # suppress the grounded suggestion.
    rows = [_candidate_row(slug="refund_eligibility")]
    runs = [
        SimpleNamespace(
            skill_slug="refund_eligibility",
            status=TrustPacketGenerationStatus.RUNNING.value,
        )
    ]
    _wire(monkeypatch, candidates=rows, runs=runs, cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    by_slug = {row.slug: row for row in floor.rows}
    assert by_slug["refund_eligibility"].state is SuggestionRowState.GROUNDED


def test_hidden_slug_excluded_and_reported(monkeypatch) -> None:  # noqa: ANN001
    # T14: a reviewer-hidden slug is excluded from rows and listed in
    # hidden_slugs.
    _wire(
        monkeypatch,
        candidates=[],
        runs=[],
        cache=[],
        hidden_slugs=frozenset({"refund_eligibility"}),
    )
    floor = _suggestions([BusinessType.ECOMMERCE])
    assert "refund_eligibility" not in {row.slug for row in floor.rows}
    assert floor.hidden_slugs == ("refund_eligibility",)


def test_hide_unhide_endpoints_roundtrip(monkeypatch) -> None:  # noqa: ANN001
    state: set[str] = set()

    def _hide(slug: str) -> frozenset[str]:
        state.add(slug)
        return frozenset(state)

    def _unhide(slug: str) -> frozenset[str]:
        state.discard(slug)
        return frozenset(state)

    monkeypatch.setattr(tp_api, "hide_slug", _hide)
    monkeypatch.setattr(tp_api, "unhide_slug", _unhide)

    hidden = tp_api.hide_trust_packet_suggestion(slug="refund_eligibility", _=_USER)
    assert hidden.hidden_slugs == ["refund_eligibility"]
    shown = tp_api.unhide_trust_packet_suggestion(slug="refund_eligibility", _=_USER)
    assert shown.hidden_slugs == []


def test_hide_rejects_invalid_slug(monkeypatch) -> None:  # noqa: ANN001
    from onyx.error_handling.exceptions import OnyxError

    monkeypatch.setattr(tp_api, "hide_slug", lambda _s: frozenset())
    try:
        tp_api.hide_trust_packet_suggestion(slug="Bad Slug!", _=_USER)
    except OnyxError as exc:
        assert "Invalid skill slug" in exc.detail
    else:  # pragma: no cover
        raise AssertionError("expected OnyxError for malformed slug")


def test_slack_disconnected_when_no_slack_connector(monkeypatch) -> None:  # noqa: ANN001
    _wire(monkeypatch, candidates=[], runs=[], cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    assert floor.slack_connected is False


def test_slack_connected_with_a_slack_connector(monkeypatch) -> None:  # noqa: ANN001
    _wire(
        monkeypatch,
        candidates=[],
        runs=[],
        cache=[],
        slack_connectors=[SimpleNamespace(id=8, source="SLACK")],
    )
    floor = _suggestions([BusinessType.ECOMMERCE])
    assert floor.slack_connected is True
