from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.status import ReadinessStatus

_NOW = datetime.datetime(2026, 6, 13, 12, 0, tzinfo=datetime.timezone.utc)
_USER = cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4()))


def _row(
    *,
    status: str = CandidateSkillStatus.DETECTED.value,
    dismissed: bool = False,
    confidence: float = 0.42,
    pr_url: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        title="Discount Approver",
        skill_slug="discount_approver",
        skill_summary="Approves discounts.",
        confidence=confidence,
        status=status,
        channel_name="#sales",
        detected_at=_NOW,
        updated_at=_NOW,
        status_updated_at=_NOW,
        source_bundle_hash=None,
        generation_run_id=None,
        evidence_refs=[{"document_id": "d1"}, {"document_id": "d2"}],
        candidate_payload={},
        pr_url=pr_url,
        dismissed_at=_NOW if dismissed else None,
    )


@pytest.fixture(autouse=True)
def _patch_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tp_api, "_now", lambda: _NOW)


@pytest.fixture(autouse=True)
def _stub_github_install(monkeypatch: pytest.MonkeyPatch) -> None:
    """The candidate list resolves the tenant GitHub target from the install
    row. These tests pass a bare ``Mock`` session and don't exercise GitHub
    state, so stub the lookup to "App not installed" (no install row)."""
    monkeypatch.setattr(tp_api, "get_github_install", lambda _db: None)


def test_list_maps_rows_to_index_items(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_row(confidence=0.42), _row(status=CandidateSkillStatus.FAILED.value)]
    captured: dict[str, object] = {}

    def _list(db, *, include_dismissed):  # noqa: ANN001, ANN202, ARG001
        captured["include_dismissed"] = include_dismissed
        return rows

    monkeypatch.setattr(tp_api, "list_all_candidate_skills", _list)

    response = tp_api.list_trust_packet_candidates(
        include_dismissed=False,
        db_session=Mock(spec=Session),
        _=_USER,
    )

    assert captured["include_dismissed"] is False
    assert len(response.candidates) == 2
    first = response.candidates[0]
    assert first.skill_slug == "discount_approver"
    assert first.confidence == 0.42
    assert first.status is CandidateSkillStatus.DETECTED
    assert first.readiness is ReadinessStatus.DRAFT
    assert first.evidence_count == 2
    assert first.channel_name == "#sales"
    assert first.dismissed is False
    # Below-threshold DETECTED and terminal FAILED are both listed.
    assert any(c.status is CandidateSkillStatus.FAILED for c in response.candidates)


def test_list_passes_include_dismissed_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def _list(db, *, include_dismissed):  # noqa: ANN001, ANN202, ARG001
        captured["include_dismissed"] = include_dismissed
        return [_row(dismissed=True)]

    monkeypatch.setattr(tp_api, "list_all_candidate_skills", _list)

    response = tp_api.list_trust_packet_candidates(
        include_dismissed=True,
        db_session=Mock(spec=Session),
        _=_USER,
    )
    assert captured["include_dismissed"] is True
    assert response.candidates[0].dismissed is True
