from __future__ import annotations

from sqlalchemy.orm import Session

from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.trust_packet_github import try_acquire_publish_advisory_lock


def test_publish_lock_blocks_same_branch_key_across_sessions(
    db_session: Session,
) -> None:
    branch_key = (
        "skilllayer/refund_eligibility/"
        "1111111111111111111111111111111111111111111111111111111111111111"
    )

    assert try_acquire_publish_advisory_lock(db_session, branch_key)

    with get_session_with_current_tenant() as second_session:
        try:
            assert not try_acquire_publish_advisory_lock(second_session, branch_key)
        finally:
            second_session.rollback()

    db_session.rollback()

    with get_session_with_current_tenant() as third_session:
        try:
            assert try_acquire_publish_advisory_lock(third_session, branch_key)
        finally:
            third_session.rollback()


def test_publish_lock_allows_different_branch_keys(
    db_session: Session,
) -> None:
    first_key = "skilllayer/refund_eligibility/" + "1" * 64
    second_key = "skilllayer/refund_eligibility/" + "2" * 64

    assert try_acquire_publish_advisory_lock(db_session, first_key)

    with get_session_with_current_tenant() as second_session:
        try:
            assert try_acquire_publish_advisory_lock(second_session, second_key)
        finally:
            second_session.rollback()
