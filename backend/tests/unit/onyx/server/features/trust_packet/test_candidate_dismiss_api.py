from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.candidate_state import CandidateDismissReason

_CANDIDATE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)


def _candidate_row() -> SimpleNamespace:
    return SimpleNamespace(
        id=_CANDIDATE_ID,
        evidence_refs=[],
        dismissed_reason=None,
        dismissed_notes=None,
        dismissed_at=None,
        dismissed_by=None,
    )


@pytest.fixture(autouse=True)
def _patch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tp_api, "_now", lambda: _NOW)
    monkeypatch.setattr(
        tp_api, "get_candidate_skill_by_id", lambda _db, _cid: _candidate_row()
    )


def test_dismiss_persists_and_omits_notes() -> None:
    session = Mock(spec=Session)
    response = tp_api.dismiss_trust_packet_candidate(
        candidate_id=_CANDIDATE_ID,
        body=tp_api.CandidateDismissRequest(
            reason=CandidateDismissReason.DUPLICATE,
            notes="reviewer-only secret",
        ),
        db_session=session,
        user=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )
    session.commit.assert_called_once()
    # The response model has no notes field at all.
    assert not hasattr(response, "dismissed_notes")
    assert "notes" not in response.model_dump()
    assert response.dismissed_at == _NOW


def test_dismiss_unknown_candidate_is_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tp_api, "get_candidate_skill_by_id", lambda _db, _cid: None)
    with pytest.raises(OnyxError) as exc:
        tp_api.dismiss_trust_packet_candidate(
            candidate_id=_CANDIDATE_ID,
            body=tp_api.CandidateDismissRequest(
                reason=CandidateDismissReason.OFF_DOMAIN, notes=None
            ),
            db_session=Mock(spec=Session),
            user=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
        )
    assert exc.value.error_code is OnyxErrorCode.NOT_FOUND
