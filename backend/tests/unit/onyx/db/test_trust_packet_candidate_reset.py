from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest

from onyx.db.trust_packet_candidate import reset_candidate_to_detected
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus


def _now() -> datetime.datetime:
    return datetime.datetime(2026, 6, 12, tzinfo=datetime.timezone.utc)


def _candidate(status: str) -> Any:
    return SimpleNamespace(
        status=status,
        status_updated_at=_now() - datetime.timedelta(days=1),
        generation_run_id=uuid4(),
        source_bundle_hash="sha256:" + "a" * 64,
        pr_url="https://github.com/parthgupta812/Skills/pull/3",
    )


def test_reset_clears_lifecycle_pointers_and_sets_detected() -> None:
    db_session = Mock()
    candidate = _candidate(CandidateSkillStatus.FAILED.value)

    reset_candidate_to_detected(db_session, candidate=candidate, now=_now())

    assert candidate.status == CandidateSkillStatus.DETECTED.value
    assert candidate.status_updated_at == _now()
    assert candidate.generation_run_id is None
    assert candidate.source_bundle_hash is None
    assert candidate.pr_url is None
    db_session.flush.assert_called_once_with()


def test_reset_from_drift_detected_raises_and_does_not_mutate() -> None:
    db_session = Mock()
    candidate = _candidate(CandidateSkillStatus.DRIFT_DETECTED.value)

    with pytest.raises(OnyxError):
        reset_candidate_to_detected(db_session, candidate=candidate, now=_now())

    assert candidate.status == CandidateSkillStatus.DRIFT_DETECTED.value
    db_session.flush.assert_not_called()
