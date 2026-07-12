from __future__ import annotations

import datetime
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import CandidateSkill
from onyx.db.trust_packet_candidate import append_drift_suppression
from onyx.db.trust_packet_candidate import get_candidate_skill_by_id
from onyx.db.trust_packet_candidate import list_open_drift_candidates_for_skill
from onyx.db.trust_packet_candidate import list_opened_skills_due_for_drift_check
from onyx.db.trust_packet_candidate import mark_skill_drift_checked
from onyx.db.trust_packet_candidate import update_candidate_status
from onyx.db.trust_packet_candidate import upsert_candidate_skill
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster

pytestmark = pytest.mark.usefixtures("tenant_context")

_HASHES: tuple[str, ...] = (
    "tp_drift_hash_never",
    "tp_drift_hash_recent",
    "tp_drift_hash_suppress",
    "tp_drift_hash_drift",
    "tp_drift_hash_drift_pg",
    "tp_drift_hash_drift_pr",
    "tp_drift_hash_drift_opened",
    "tp_drift_hash_other_skill",
    "tp_drift_hash_detected",
)


@pytest.fixture(autouse=True)
def _candidate_cleanup(db_session: Session) -> Generator[None, None, None]:
    try:
        yield
    finally:
        db_session.rollback()
        db_session.query(CandidateSkill).filter(
            CandidateSkill.cluster_hash.in_(_HASHES)
        ).delete(synchronize_session="fetch")
        db_session.commit()


def _now() -> datetime.datetime:
    return datetime.datetime(2026, 6, 12, tzinfo=datetime.timezone.utc)


def _cluster(
    cluster_hash: str,
    *,
    skill_slug: str = "refund_eligibility",
    confidence: float = 0.9,
) -> DetectedCandidateCluster:
    candidate = SlackSkillCandidate(
        candidate_id=f"cand_{cluster_hash}",
        title="Refund eligibility",
        skill_slug=skill_slug,
        structure_reference_slug=f"{skill_slug}_structure",
        skill_summary="Decide refund eligibility.",
        likely_trigger="customer asks for a refund",
        required_inputs=("customer_id",),
        runtime_hint="python",
        confidence=confidence,
        evidence_refs=(
            SlackSkillDiscoveryEvidenceRef(
                rank=1,
                source_id="src_slack_1",
                document_id="slack://C123MARKETING/msg1",
                channel_id="C123MARKETING",
                channel_name="support",
                message_ts="1716400000.000100",
                content_hash="sha256:" + "9" * 64,
                excerpt="Refund policy excerpt.",
                summary="Decisive refund policy guidance.",
            ),
        ),
    )
    return DetectedCandidateCluster(
        cluster_hash=cluster_hash,
        candidate=candidate,
        confidence=confidence,
        member_candidate_ids=(f"cand_{cluster_hash}",),
    )


def _insert_opened(
    db_session: Session,
    *,
    cluster_hash: str,
    skill_slug: str = "refund_eligibility",
) -> CandidateSkill:
    row = upsert_candidate_skill(
        db_session,
        cluster=_cluster(cluster_hash, skill_slug=skill_slug),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    for next_status in (
        CandidateSkillStatus.PENDING_GENERATION,
        CandidateSkillStatus.PENDING_PR,
        CandidateSkillStatus.OPENED,
    ):
        update_candidate_status(
            db_session,
            candidate=row,
            requested_status=next_status,
            now=_now(),
        )
    db_session.commit()
    return row


def _advance_to(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    target: CandidateSkillStatus,
) -> None:
    # Advance a DRIFT_DETECTED row forward along PENDING_GENERATION/PENDING_PR.
    sequence = {
        CandidateSkillStatus.DRIFT_DETECTED: [CandidateSkillStatus.DRIFT_DETECTED],
        CandidateSkillStatus.PENDING_GENERATION: [
            CandidateSkillStatus.PENDING_GENERATION
        ],
        CandidateSkillStatus.PENDING_PR: [
            CandidateSkillStatus.PENDING_GENERATION,
            CandidateSkillStatus.PENDING_PR,
        ],
        CandidateSkillStatus.OPENED: [
            CandidateSkillStatus.PENDING_GENERATION,
            CandidateSkillStatus.PENDING_PR,
            CandidateSkillStatus.OPENED,
        ],
    }[target]
    for step in sequence:
        update_candidate_status(
            db_session,
            candidate=candidate,
            requested_status=step,
            now=_now(),
        )
    db_session.commit()


def test_opened_skills_due_excludes_recently_checked(db_session: Session) -> None:
    never = _insert_opened(db_session, cluster_hash="tp_drift_hash_never")
    recent = _insert_opened(db_session, cluster_hash="tp_drift_hash_recent")
    now = _now()
    mark_skill_drift_checked(
        db_session, candidate=recent, now=now - datetime.timedelta(hours=1)
    )
    db_session.commit()

    due = list_opened_skills_due_for_drift_check(
        db_session, now=now, min_interval=datetime.timedelta(hours=24)
    )
    hashes = {row.cluster_hash for row in due}
    assert "tp_drift_hash_never" in hashes
    assert "tp_drift_hash_recent" not in hashes
    # safety: row identity is the never-checked OPENED skill we inserted
    assert any(r.id == never.id for r in due)


def test_mark_skill_drift_checked_sets_timestamp(db_session: Session) -> None:
    row = _insert_opened(db_session, cluster_hash="tp_drift_hash_never")
    assert row.last_drift_checked_at is None
    now = _now()
    mark_skill_drift_checked(db_session, candidate=row, now=now)
    db_session.commit()
    refreshed = get_candidate_skill_by_id(db_session, row.id)
    assert refreshed is not None
    assert refreshed.last_drift_checked_at == now


def test_append_drift_suppression_appends_event(db_session: Session) -> None:
    row = _insert_opened(db_session, cluster_hash="tp_drift_hash_suppress")
    assert row.drift_history == []
    now = _now()
    append_drift_suppression(
        db_session,
        candidate=row,
        jaccard=0.83,
        evidence_size=12,
        duplicate_of_cluster_hash="abc123",
        now=now,
    )
    db_session.commit()
    refreshed = get_candidate_skill_by_id(db_session, row.id)
    assert refreshed is not None
    assert len(refreshed.drift_history) == 1
    event = refreshed.drift_history[0]
    assert event["kind"] == "suppressed"
    assert event["jaccard"] == 0.83
    assert event["evidence_size"] == 12
    assert event["duplicate_of_cluster_hash"] == "abc123"
    assert "at" in event


def test_list_open_drift_candidates_for_skill_filters_by_slug_and_state(
    db_session: Session,
) -> None:
    from onyx.db.trust_packet_candidate import insert_drift_candidate

    # Drift candidate at each in-flight drift state, all for slug "refund_eligibility"
    insert_drift_candidate(
        db_session,
        cluster=_cluster("tp_drift_hash_drift", skill_slug="refund_eligibility"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    drift_pg = insert_drift_candidate(
        db_session,
        cluster=_cluster("tp_drift_hash_drift_pg", skill_slug="refund_eligibility"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    _advance_to(
        db_session, candidate=drift_pg, target=CandidateSkillStatus.PENDING_GENERATION
    )
    drift_pr = insert_drift_candidate(
        db_session,
        cluster=_cluster("tp_drift_hash_drift_pr", skill_slug="refund_eligibility"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    _advance_to(db_session, candidate=drift_pr, target=CandidateSkillStatus.PENDING_PR)
    # Drift row advanced all the way to OPENED — must be excluded.
    drift_opened = insert_drift_candidate(
        db_session,
        cluster=_cluster("tp_drift_hash_drift_opened", skill_slug="refund_eligibility"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    _advance_to(db_session, candidate=drift_opened, target=CandidateSkillStatus.OPENED)
    # A different-skill drift row — must be excluded.
    insert_drift_candidate(
        db_session,
        cluster=_cluster("tp_drift_hash_other_skill", skill_slug="other_skill"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    # A plain DETECTED row in the same slug — must be excluded (only open drift counts).
    upsert_candidate_skill(
        db_session,
        cluster=_cluster("tp_drift_hash_detected", skill_slug="refund_eligibility"),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    db_session.commit()

    open_drift = list_open_drift_candidates_for_skill(
        db_session, skill_slug="refund_eligibility"
    )
    hashes = {row.cluster_hash for row in open_drift}
    assert "tp_drift_hash_drift" in hashes
    assert "tp_drift_hash_drift_pg" in hashes
    assert "tp_drift_hash_drift_pr" in hashes
    assert "tp_drift_hash_drift_opened" not in hashes
    assert "tp_drift_hash_other_skill" not in hashes
    assert "tp_drift_hash_detected" not in hashes
    assert all(row.skill_slug == "refund_eligibility" for row in open_drift)
