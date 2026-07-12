from __future__ import annotations

import datetime
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import CandidateSkill
from onyx.db.trust_packet_candidate import apply_candidate_dismissal
from onyx.db.trust_packet_candidate import candidate_dismissal_stats
from onyx.db.trust_packet_candidate import get_candidate_skill_by_cluster_hash
from onyx.db.trust_packet_candidate import list_candidate_skills
from onyx.db.trust_packet_candidate import list_recent_dismissals_for_feedback
from onyx.db.trust_packet_candidate import upsert_candidate_skill
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.candidate_state import CandidateDismissReason
from onyx.skills.trust_packet.dismissal_feedback import MAX_DISMISSALS_IN_PREPEND
from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster

pytestmark = pytest.mark.usefixtures("tenant_context")

_HASHES = ("tp_cand_hash_1", "tp_cand_hash_2")
_FEEDBACK_HASHES: tuple[str, ...] = tuple(
    f"tp_cand_feedback_test_{i}" for i in range(MAX_DISMISSALS_IN_PREPEND + 5)
) + (
    "tp_cand_feedback_test_duplicate",
    "tp_cand_feedback_test_deferred",
    "tp_cand_feedback_test_canary",
)
_STATS_HASHES: tuple[str, ...] = tuple(f"tp_cand_stats_test_{i}" for i in range(5))
_ALL_CLEANUP_HASHES: tuple[str, ...] = _HASHES + _FEEDBACK_HASHES + _STATS_HASHES


@pytest.fixture(autouse=True)
def _candidate_cleanup(db_session: Session) -> Generator[None, None, None]:
    try:
        yield
    finally:
        db_session.rollback()
        db_session.query(CandidateSkill).filter(
            CandidateSkill.cluster_hash.in_(_ALL_CLEANUP_HASHES)
        ).delete(synchronize_session="fetch")
        db_session.commit()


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


def _now() -> datetime.datetime:
    return datetime.datetime(2026, 6, 10, tzinfo=datetime.timezone.utc)


def test_candidate_written_is_visible_in_store(db_session: Session) -> None:
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(_HASHES[0]),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
        detected_at=_now(),
    )
    db_session.commit()

    row = get_candidate_skill_by_cluster_hash(db_session, _HASHES[0])
    assert row is not None
    assert row.skill_slug == "refund_eligibility"
    assert row.confidence == 0.9
    assert row.candidate_payload["candidate_id"] == f"cand_{_HASHES[0]}"
    assert _HASHES[0] in {c.cluster_hash for c in list_candidate_skills(db_session)}


def test_upsert_is_idempotent_on_cluster_hash(db_session: Session) -> None:
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(_HASHES[1], confidence=0.5),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=1,
        detected_at=_now(),
    )
    db_session.commit()
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(_HASHES[1], confidence=0.95),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=2,
        detected_at=_now(),
    )
    db_session.commit()

    rows = [
        c for c in list_candidate_skills(db_session) if c.cluster_hash == _HASHES[1]
    ]
    assert len(rows) == 1  # no duplicate row across cycles
    assert rows[0].confidence == 0.95  # refreshed in place
    assert rows[0].documents_considered == 2


def test_detected_at_is_insert_only_across_cycles(db_session: Session) -> None:
    # M3: detected_at records first-seen time and must survive re-detection so
    # list ordering surfaces genuinely new clusters, not every re-seen one.
    first_seen = datetime.datetime(2026, 6, 10, 8, 0, tzinfo=datetime.timezone.utc)
    later = datetime.datetime(2026, 6, 10, 9, 0, tzinfo=datetime.timezone.utc)
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(_HASHES[0], confidence=0.5),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=1,
        detected_at=first_seen,
    )
    db_session.commit()
    first_row = get_candidate_skill_by_cluster_hash(db_session, _HASHES[0])
    assert first_row is not None
    first_updated_at = first_row.updated_at

    # Re-detection in a later cycle passes a newer detected_at; it must be ignored.
    upsert_candidate_skill(
        db_session,
        cluster=_cluster(_HASHES[0], confidence=0.95),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=2,
        detected_at=later,
    )
    db_session.commit()

    row = get_candidate_skill_by_cluster_hash(db_session, _HASHES[0])
    assert row is not None
    assert row.confidence == 0.95  # mutable fields refresh in place
    assert row.documents_considered == 2
    assert row.detected_at == first_seen  # first-seen time preserved (M3)
    assert row.updated_at >= first_updated_at  # refresh bumps updated_at


def test_unknown_cluster_hash_returns_none_not_other_rows(db_session: Session) -> None:
    # Read path is value+session scoped — a miss returns None, never a neighbour.
    assert (
        get_candidate_skill_by_cluster_hash(db_session, "tp_cand_does_not_exist")
        is None
    )


def _dismissed_cluster(
    cluster_hash: str, *, skill_summary: str, confidence: float = 0.9
) -> DetectedCandidateCluster:
    candidate = SlackSkillCandidate(
        candidate_id=f"cand_{cluster_hash}",
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility_structure",
        skill_summary=skill_summary,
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


def _insert_and_dismiss(
    db_session: Session,
    *,
    cluster_hash: str,
    skill_summary: str,
    reason: CandidateDismissReason,
    dismissed_at: datetime.datetime,
    notes: str | None = None,
) -> None:
    upsert_candidate_skill(
        db_session,
        cluster=_dismissed_cluster(cluster_hash, skill_summary=skill_summary),
        channel_id="C1",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=1,
        detected_at=_now(),
    )
    db_session.commit()
    row = get_candidate_skill_by_cluster_hash(db_session, cluster_hash)
    assert row is not None
    apply_candidate_dismissal(
        db_session,
        candidate=row,
        reason=reason,
        notes=notes,
        dismissed_by="reviewer@example.com",
        now=dismissed_at,
    )
    db_session.commit()


def test_list_recent_dismissals_for_feedback_excludes_duplicate_and_deferred(
    db_session: Session,
) -> None:
    # Insert 22 IRRELEVANT dismissals at strictly increasing dismissed_at.
    base = _now()
    irrelevant_count = MAX_DISMISSALS_IN_PREPEND + 2  # 22
    for i in range(irrelevant_count):
        _insert_and_dismiss(
            db_session,
            cluster_hash=f"tp_cand_feedback_test_{i}",
            skill_summary=f"irrelevant claim {i}",
            reason=CandidateDismissReason.IRRELEVANT,
            dismissed_at=base + datetime.timedelta(seconds=i),
        )

    # Insert one DUPLICATE and one GOOD_BUT_DEFERRED — these must be excluded.
    _insert_and_dismiss(
        db_session,
        cluster_hash="tp_cand_feedback_test_duplicate",
        skill_summary="duplicate claim text",
        reason=CandidateDismissReason.DUPLICATE,
        dismissed_at=base + datetime.timedelta(seconds=100),
    )
    _insert_and_dismiss(
        db_session,
        cluster_hash="tp_cand_feedback_test_deferred",
        skill_summary="deferred claim text",
        reason=CandidateDismissReason.GOOD_BUT_DEFERRED,
        dismissed_at=base + datetime.timedelta(seconds=101),
    )

    # FEEDBACK-02 canary: dismissed_notes must NEVER appear in claim_excerpt.
    _insert_and_dismiss(
        db_session,
        cluster_hash="tp_cand_feedback_test_canary",
        skill_summary="normal claim text",
        reason=CandidateDismissReason.WRONG_POLICY,
        dismissed_at=base + datetime.timedelta(seconds=200),
        notes="SECRET_NOTE_LEAK_CANARY",
    )

    items = list_recent_dismissals_for_feedback(db_session)

    # Capped at MAX_DISMISSALS_IN_PREPEND (20).
    assert len(items) == MAX_DISMISSALS_IN_PREPEND

    # FEEDBACK-02: notes must NEVER leak into claim_excerpt.
    for item in items:
        assert "SECRET_NOTE_LEAK_CANARY" not in item.claim_excerpt

    excerpts = [item.claim_excerpt for item in items]

    # The DUPLICATE and GOOD_BUT_DEFERRED rows must be excluded.
    assert "duplicate claim text" not in excerpts
    assert "deferred claim text" not in excerpts

    # The canary row IS feedback-eligible (WRONG_POLICY) — must be present with
    # claim_excerpt sourced from skill_summary, NOT dismissed_notes.
    assert "normal claim text" in excerpts

    # Newest-first ordering: canary (200s) is newest, IRRELEVANT 21 (21s) is
    # the next newest, ..., 20 oldest IRRELEVANT entries fill the slots.
    assert items[0].claim_excerpt == "normal claim text"

    # Only structured enum + claim_excerpt are exposed.
    for item in items:
        assert isinstance(item.reason, CandidateDismissReason)
        assert item.reason not in {
            CandidateDismissReason.DUPLICATE,
            CandidateDismissReason.GOOD_BUT_DEFERRED,
        }


def test_candidate_dismissal_stats_counts_total_and_dismissed(
    db_session: Session,
) -> None:
    # Capture baseline so leaked rows from prior tests don't break absolute count.
    total_before, dismissed_before = candidate_dismissal_stats(db_session)

    base = _now()
    # Insert 5 candidates.
    for i in range(5):
        upsert_candidate_skill(
            db_session,
            cluster=_dismissed_cluster(
                f"tp_cand_stats_test_{i}", skill_summary=f"stats claim {i}"
            ),
            channel_id="C1",
            channel_name="support",
            workspace_domain="acme",
            documents_considered=1,
            detected_at=base,
        )
    db_session.commit()

    # Dismiss exactly 3 of them.
    for i in range(3):
        row = get_candidate_skill_by_cluster_hash(db_session, f"tp_cand_stats_test_{i}")
        assert row is not None
        apply_candidate_dismissal(
            db_session,
            candidate=row,
            reason=CandidateDismissReason.IRRELEVANT,
            notes=None,
            dismissed_by="reviewer@example.com",
            now=base + datetime.timedelta(seconds=i),
        )
    db_session.commit()

    total_after, dismissed_after = candidate_dismissal_stats(db_session)
    assert (total_after - total_before, dismissed_after - dismissed_before) == (5, 3)
