from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

from onyx.db.trust_packet_skill import delete_trust_packet_skill

SKILL_SLUG = "refund_eligibility"


def test_delete_trust_packet_skill_aggregates_deleted_row_counts() -> None:
    db_session = Mock()
    # Order: projection delete, pilot delete, generation-run delete, candidate reset.
    db_session.execute.side_effect = [
        SimpleNamespace(rowcount=2),
        SimpleNamespace(rowcount=1),
        SimpleNamespace(rowcount=3),
        SimpleNamespace(rowcount=4),
    ]

    deleted = delete_trust_packet_skill(db_session, skill_slug=SKILL_SLUG)

    assert db_session.execute.call_count == 4
    assert deleted.projection_cache_deleted == 2
    assert deleted.pilot_outcomes_deleted == 1
    assert deleted.generation_runs_deleted == 3
    assert deleted.candidates_reset == 4
    assert deleted.deleted_any is True


def test_delete_trust_packet_skill_treats_empty_counts_as_not_found() -> None:
    db_session = Mock()
    db_session.execute.side_effect = [
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=None),
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=0),
    ]

    deleted = delete_trust_packet_skill(db_session, skill_slug=SKILL_SLUG)

    assert deleted.candidates_reset == 0
    assert deleted.deleted_any is False


def test_delete_trust_packet_skill_reset_only_still_counts_as_deleted() -> None:
    # The 10-stuck-rows case: runs/projection/pilot already gone, but resetting
    # linked candidates must still let the route commit (not raise NOT_FOUND).
    db_session = Mock()
    db_session.execute.side_effect = [
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=0),
        SimpleNamespace(rowcount=2),
    ]

    deleted = delete_trust_packet_skill(db_session, skill_slug=SKILL_SLUG)

    assert deleted.candidates_reset == 2
    assert deleted.deleted_any is True
