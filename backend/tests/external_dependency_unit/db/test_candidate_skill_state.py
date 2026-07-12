from __future__ import annotations

import datetime
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import CandidateSkill
from onyx.db.trust_packet_candidate import list_detected_candidates
from onyx.db.trust_packet_candidate import update_candidate_status
from onyx.db.trust_packet_candidate import upsert_candidate_skill
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster

pytestmark = pytest.mark.usefixtures("tenant_context")

_HASHES = ("tp_state_hash_1", "tp_state_hash_2", "tp_state_hash_3")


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


def _utc(now: int = 0) -> datetime.datetime:
    base = datetime.datetime(2026, 6, 10, tzinfo=datetime.timezone.utc)
    return base + datetime.timedelta(seconds=now)


def _cluster(cluster_hash: str, *, confidence: float = 0.9) -> DetectedCandidateCluster:
    candidate = SlackSkillCandidate(
        candidate_id=f"cand_{cluster_hash}",
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility_structure",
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


def _insert_detected_candidate(
    db_session: Session, *, cluster_hash: str
) -> CandidateSkill:
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(cluster_hash),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_utc(),
    )
    db_session.commit()
    return (
        db_session.query(CandidateSkill)
        .filter(CandidateSkill.cluster_hash == cluster_hash)
        .one()
    )


def test_new_candidate_defaults_to_detected(db_session: Session) -> None:
    candidate = _insert_detected_candidate(db_session, cluster_hash=_HASHES[0])
    assert candidate.status == CandidateSkillStatus.DETECTED.value
    assert candidate in list_detected_candidates(db_session)


def test_full_forward_lifecycle(db_session: Session) -> None:
    candidate = _insert_detected_candidate(db_session, cluster_hash=_HASHES[1])
    update_candidate_status(
        db_session,
        candidate=candidate,
        requested_status=CandidateSkillStatus.PENDING_GENERATION,
        now=_utc(1),
        source_bundle_hash="sha256:" + "a" * 64,
    )
    update_candidate_status(
        db_session,
        candidate=candidate,
        requested_status=CandidateSkillStatus.PENDING_PR,
        now=_utc(2),
    )
    update_candidate_status(
        db_session,
        candidate=candidate,
        requested_status=CandidateSkillStatus.OPENED,
        now=_utc(3),
        pr_url="https://github.com/parthgupta812/Skills/pull/7",
    )
    db_session.commit()
    assert candidate.status == CandidateSkillStatus.OPENED.value
    assert candidate.pr_url is not None
    assert candidate.pr_url.endswith("/pull/7")
    assert candidate not in list_detected_candidates(db_session)


def test_skip_transition_raises(db_session: Session) -> None:
    candidate = _insert_detected_candidate(db_session, cluster_hash=_HASHES[2])
    with pytest.raises(OnyxError) as exc:
        update_candidate_status(
            db_session,
            candidate=candidate,
            requested_status=CandidateSkillStatus.OPENED,
            now=_utc(1),
        )
    assert "TP_CANDIDATE_INVALID_TRANSITION" in exc.value.detail
