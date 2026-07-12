from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet.api import get_trust_packet_candidate
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.status import ReadinessStatus

_CANDIDATE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)


def _row() -> SimpleNamespace:
    return SimpleNamespace(
        id=_CANDIDATE_ID,
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        skill_summary="Decide refund eligibility.",
        status=CandidateSkillStatus.OPENED.value,
        status_updated_at=_NOW,
        updated_at=_NOW,
        generation_run_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        source_bundle_hash="sha256:" + "a" * 64,
        pr_url=None,
        channel_name="support",
        evidence_refs=[],
        candidate_payload={
            "likely_trigger": "x",
            "required_inputs": [],
            "runtime_hint": "python",
        },
    )


@pytest.fixture(autouse=True)
def _stub_github_install(monkeypatch: pytest.MonkeyPatch) -> None:
    """The candidate projection resolves the tenant GitHub target from the
    install row. These tests pass a bare ``Mock`` session and don't exercise
    GitHub state, so stub the lookup to "App not installed" (no install row)."""
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_github_install",
        lambda _db: None,
    )


def test_route_returns_projection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_candidate_skill_by_id",
        lambda _db_session, _candidate_id: _row(),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_current_tenant_id",
        lambda: "tenant-test",
    )
    result = get_trust_packet_candidate(
        candidate_id=_CANDIDATE_ID,
        db_session=Mock(spec=Session),
        _=Mock(spec=User),
    )
    assert result.id == str(_CANDIDATE_ID)
    assert result.status is ReadinessStatus.READY
    assert result.candidate_status is CandidateSkillStatus.OPENED


def test_route_raises_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_candidate_skill_by_id",
        lambda _db_session, _candidate_id: None,
    )
    with pytest.raises(OnyxError) as exc_info:
        get_trust_packet_candidate(
            candidate_id=_CANDIDATE_ID,
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc_info.value.error_code is OnyxErrorCode.NOT_FOUND


def test_route_mints_preview_tokens_for_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_current_tenant_id",
        lambda: "tenant-test",
    )
    row_with_source = _row()
    row_with_source.evidence_refs = [
        {"document_id": "slack__C1__1.0", "channel_name": "support"}
    ]
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_candidate_skill_by_id",
        lambda _db_session, _candidate_id: row_with_source,
    )
    result = get_trust_packet_candidate(
        candidate_id=_CANDIDATE_ID,
        db_session=Mock(spec=Session),
        _=Mock(spec=User),
    )
    assert len(result.sources) == 1
    first = result.sources[0]
    assert first.preview_token is not None
    assert first.preview_token_expires_at is not None
