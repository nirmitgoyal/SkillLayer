from __future__ import annotations

import datetime
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import CandidateSkill
from onyx.db.trust_packet_candidate import prune_superseded_candidate_skills
from onyx.db.trust_packet_candidate import upsert_candidate_skill
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster

pytestmark = pytest.mark.usefixtures("tenant_context")

_PREFIX = "tp_retention_test_"
_NUM_DETECTED = 6


def _all_hashes() -> tuple[str, ...]:
    return tuple(f"{_PREFIX}{i}" for i in range(_NUM_DETECTED)) + (
        f"{_PREFIX}drift",
        f"{_PREFIX}inflight",
        f"{_PREFIX}dismissed",
        f"{_PREFIX}other_slug",
    )


@pytest.fixture(autouse=True)
def _cleanup(db_session: Session) -> Generator[None, None, None]:
    try:
        yield
    finally:
        db_session.rollback()
        db_session.query(CandidateSkill).filter(
            CandidateSkill.cluster_hash.in_(_all_hashes())
        ).delete(synchronize_session="fetch")
        db_session.commit()


def _cluster(
    cluster_hash: str,
    *,
    skill_slug: str = "refund_eligibility",
    num_docs: int = 1,
) -> DetectedCandidateCluster:
    # Distinct document_ids per cluster -> distinct evidence fingerprint -> a
    # genuinely separate row (and a higher evidence_strength as num_docs grows).
    evidence_refs = tuple(
        SlackSkillDiscoveryEvidenceRef(
            rank=i + 1,
            source_id=f"src_{cluster_hash}_{i}",
            document_id=f"slack://C123/{cluster_hash}/doc{i}",
            channel_id="C123",
            channel_name="support",
            message_ts=f"171640000{i}.000100",
            content_hash="sha256:" + f"{i}".rjust(64, "0"),
            excerpt="Refund policy excerpt.",
            summary="Decisive refund policy guidance.",
        )
        for i in range(num_docs)
    )
    candidate = SlackSkillCandidate(
        candidate_id=f"cand_{cluster_hash}",
        title="Refund eligibility",
        skill_slug=skill_slug,
        structure_reference_slug=f"{skill_slug}_structure",
        skill_summary="Decide refund eligibility.",
        likely_trigger="customer asks for a refund",
        required_inputs=("customer_id",),
        runtime_hint="python",
        confidence=0.9,
        evidence_refs=evidence_refs,
    )
    return DetectedCandidateCluster(
        cluster_hash=cluster_hash,
        candidate=candidate,
        confidence=0.9,
        member_candidate_ids=(f"cand_{cluster_hash}",),
    )


def _insert(
    db_session: Session,
    cluster_hash: str,
    *,
    skill_slug: str = "refund_eligibility",
    num_docs: int = 1,
) -> CandidateSkill:
    row = upsert_candidate_skill(
        db_session,
        cluster=_cluster(cluster_hash, skill_slug=skill_slug, num_docs=num_docs),
        channel_id="C123",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=num_docs,
        detected_at=datetime.datetime(2026, 6, 10, tzinfo=datetime.timezone.utc),
    )
    return row


def test_prune_bounds_same_slug_detected_rows(db_session: Session) -> None:
    # Six drifting DETECTED rows for one slug, increasing grounding strength.
    for i in range(_NUM_DETECTED):
        _insert(db_session, f"{_PREFIX}{i}", num_docs=i + 1)
    db_session.commit()

    pruned = prune_superseded_candidate_skills(db_session, keep_per_slug=3)
    db_session.commit()

    assert pruned == _NUM_DETECTED - 3
    survivors = (
        db_session.query(CandidateSkill)
        .filter(CandidateSkill.skill_slug == "refund_eligibility")
        .filter(CandidateSkill.cluster_hash.like(f"{_PREFIX}%"))
        .all()
    )
    assert len(survivors) == 3
    # The three strongest (most docs: 6, 5, 4) survive.
    assert {s.cluster_hash for s in survivors} == {
        f"{_PREFIX}5",
        f"{_PREFIX}4",
        f"{_PREFIX}3",
    }


def test_prune_leaves_non_detected_and_dismissed_rows_untouched(
    db_session: Session,
) -> None:
    # One DETECTED row that would survive anyway, plus rows the prune must never
    # touch: a drift candidate, an in-flight one, a dismissed one, another slug.
    _insert(db_session, f"{_PREFIX}0", num_docs=1)
    drift = _insert(db_session, f"{_PREFIX}drift", num_docs=1)
    drift.status = CandidateSkillStatus.DRIFT_DETECTED.value
    inflight = _insert(db_session, f"{_PREFIX}inflight", num_docs=1)
    inflight.status = CandidateSkillStatus.PENDING_GENERATION.value
    dismissed = _insert(db_session, f"{_PREFIX}dismissed", num_docs=1)
    dismissed.dismissed_at = datetime.datetime(
        2026, 6, 11, tzinfo=datetime.timezone.utc
    )
    _insert(db_session, f"{_PREFIX}other_slug", skill_slug="return_window", num_docs=1)
    db_session.commit()

    pruned = prune_superseded_candidate_skills(db_session, keep_per_slug=1)
    db_session.commit()

    # Only DETECTED/undismissed/no-run rows are prunable, and each slug has just
    # one such row, so nothing is pruned.
    assert pruned == 0
    survivors = {
        s.cluster_hash
        for s in db_session.query(CandidateSkill)
        .filter(CandidateSkill.cluster_hash.like(f"{_PREFIX}%"))
        .all()
    }
    assert survivors == {
        f"{_PREFIX}0",
        f"{_PREFIX}drift",
        f"{_PREFIX}inflight",
        f"{_PREFIX}dismissed",
        f"{_PREFIX}other_slug",
    }
