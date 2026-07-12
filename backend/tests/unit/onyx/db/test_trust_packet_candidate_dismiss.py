from __future__ import annotations

import datetime
from types import SimpleNamespace
from unittest.mock import Mock

from sqlalchemy.orm import Session

from onyx.db.trust_packet_candidate import apply_candidate_dismissal
from onyx.skills.trust_packet.candidate_state import CandidateDismissReason

_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)


def test_apply_candidate_dismissal_sets_fields() -> None:
    candidate = SimpleNamespace(
        dismissed_reason=None,
        dismissed_notes=None,
        dismissed_at=None,
        dismissed_by=None,
    )
    session = Mock(spec=Session)
    apply_candidate_dismissal(
        session,
        candidate=candidate,
        reason=CandidateDismissReason.DUPLICATE,
        notes="Same as refund_v1",
        dismissed_by="dana@acme.test",
        now=_NOW,
    )
    assert candidate.dismissed_reason == CandidateDismissReason.DUPLICATE.value
    assert candidate.dismissed_notes == "Same as refund_v1"
    assert candidate.dismissed_at == _NOW
    assert candidate.dismissed_by == "dana@acme.test"
    session.flush.assert_called_once()


def test_apply_candidate_dismissal_blank_notes_become_null() -> None:
    candidate = SimpleNamespace(
        dismissed_reason=None,
        dismissed_notes=None,
        dismissed_at=None,
        dismissed_by=None,
    )
    apply_candidate_dismissal(
        Mock(spec=Session),
        candidate=candidate,
        reason=CandidateDismissReason.IRRELEVANT,
        notes="   ",
        dismissed_by="dana@acme.test",
        now=_NOW,
    )
    assert candidate.dismissed_notes is None
