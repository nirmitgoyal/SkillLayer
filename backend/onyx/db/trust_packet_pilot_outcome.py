from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketPilotOutcome
from onyx.db.models import TrustPacketReviewedImportGate
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.pilot_outcome import assert_reviewed_import_allowed
from onyx.skills.trust_packet.pilot_outcome import installable_slug_for_skill
from onyx.skills.trust_packet.pilot_outcome import PilotBlockerState
from onyx.skills.trust_packet.pilot_outcome import PilotGithubMergeState
from onyx.skills.trust_packet.pilot_outcome import PilotOutcomeEvidence
from onyx.skills.trust_packet.pilot_outcome import PilotReviewerDecision
from onyx.skills.trust_packet.pilot_outcome import PilotRuntimeTestStatus
from onyx.skills.trust_packet.pilot_outcome import validate_pilot_outcome
from onyx.skills.trust_packet.projection import ProjectionCheckStatus


def create_pilot_outcome(
    *,
    db_session: Session,
    outcome: PilotOutcomeEvidence,
    recorded_by: str,
    recorded_at: datetime,
    commit: bool = True,
) -> TrustPacketPilotOutcome:
    validated = validate_pilot_outcome(outcome)
    row = TrustPacketPilotOutcome(
        skill_slug=validated.skill_slug,
        source_bundle_hash=validated.source_bundle_hash,
        pr_url=validated.pr_url,
        pr_head_sha=validated.pr_head_sha,
        validated_head_sha=validated.validated_head_sha,
        check_status=validated.check_status.value,
        reviewer_email=validated.reviewer_email,
        reviewer_decision=validated.reviewer_decision.value,
        github_merge_state=validated.github_merge_state.value,
        blocker_state=validated.blocker_state.value,
        runtime_profile=validated.runtime_profile,
        runtime_test_status=validated.runtime_test_status.value,
        runtime_test_owner=validated.runtime_test_owner,
        runtime_test_notes=validated.runtime_test_notes,
        recorded_by=recorded_by,
        recorded_at=recorded_at,
    )
    db_session.add(row)
    if commit:
        db_session.commit()
        db_session.refresh(row)
    else:
        db_session.flush()
    return row


def get_latest_pilot_outcome(
    db_session: Session,
    skill_slug: str,
) -> TrustPacketPilotOutcome | None:
    stmt = (
        select(TrustPacketPilotOutcome)
        .where(TrustPacketPilotOutcome.skill_slug == skill_slug)
        .order_by(
            TrustPacketPilotOutcome.recorded_at.desc(),
            TrustPacketPilotOutcome.created_at.desc(),
            TrustPacketPilotOutcome.id.desc(),
        )
        .limit(1)
    )
    return db_session.scalar(stmt)


def get_pilot_outcome_by_id(
    db_session: Session,
    pilot_outcome_id: UUID,
) -> TrustPacketPilotOutcome | None:
    return db_session.scalar(
        select(TrustPacketPilotOutcome).where(
            TrustPacketPilotOutcome.id == pilot_outcome_id
        )
    )


def get_reviewed_import_gate(
    db_session: Session,
    *,
    skill_slug: str,
    source_bundle_hash: str,
) -> TrustPacketReviewedImportGate | None:
    stmt = select(TrustPacketReviewedImportGate).where(
        TrustPacketReviewedImportGate.skill_slug == skill_slug,
        TrustPacketReviewedImportGate.source_bundle_hash == source_bundle_hash,
    )
    return db_session.scalar(stmt)


def create_reviewed_import_gate(
    *,
    db_session: Session,
    pilot_outcome_id: UUID,
    imported_by: str,
    imported_at: datetime,
    commit: bool = True,
) -> TrustPacketReviewedImportGate:
    outcome_row = get_pilot_outcome_by_id(db_session, pilot_outcome_id)
    if outcome_row is None:
        raise OnyxError(OnyxErrorCode.NOT_FOUND, "Pilot outcome not found")

    outcome = PilotOutcomeEvidence(
        skill_slug=outcome_row.skill_slug,
        source_bundle_hash=outcome_row.source_bundle_hash,
        pr_url=outcome_row.pr_url,
        pr_head_sha=outcome_row.pr_head_sha,
        validated_head_sha=outcome_row.validated_head_sha,
        check_status=ProjectionCheckStatus(outcome_row.check_status),
        reviewer_email=outcome_row.reviewer_email,
        reviewer_decision=PilotReviewerDecision(outcome_row.reviewer_decision),
        github_merge_state=PilotGithubMergeState(outcome_row.github_merge_state),
        blocker_state=PilotBlockerState(outcome_row.blocker_state),
        runtime_profile=outcome_row.runtime_profile,
        runtime_test_status=PilotRuntimeTestStatus(outcome_row.runtime_test_status),
        runtime_test_owner=outcome_row.runtime_test_owner,
        runtime_test_notes=outcome_row.runtime_test_notes,
    )
    assert_reviewed_import_allowed(outcome)

    insert_stmt = pg_insert(TrustPacketReviewedImportGate).values(
        pilot_outcome_id=outcome_row.id,
        skill_slug=outcome.skill_slug,
        source_bundle_hash=outcome.source_bundle_hash,
        installable_skill_slug=installable_slug_for_skill(outcome.skill_slug),
        imported_by=imported_by,
        imported_at=imported_at,
    )
    insert_stmt = insert_stmt.on_conflict_do_nothing(
        constraint="uq_trust_packet_reviewed_import_gate_skill_source"
    )
    db_session.execute(insert_stmt)

    row = get_reviewed_import_gate(
        db_session,
        skill_slug=outcome.skill_slug,
        source_bundle_hash=outcome.source_bundle_hash,
    )
    if row is None:
        raise OnyxError(OnyxErrorCode.INTERNAL_ERROR, "Reviewed import gate lost")

    if commit:
        db_session.commit()
        db_session.refresh(row)
    else:
        db_session.flush()
    return row


def create_verified_reviewed_import_gate(
    *,
    db_session: Session,
    outcome: PilotOutcomeEvidence,
    recorded_by: str,
    recorded_at: datetime,
    imported_by: str,
    imported_at: datetime,
) -> TrustPacketReviewedImportGate:
    validated = validate_pilot_outcome(outcome)
    assert_reviewed_import_allowed(validated)

    existing_gate = get_reviewed_import_gate(
        db_session,
        skill_slug=validated.skill_slug,
        source_bundle_hash=validated.source_bundle_hash,
    )
    if existing_gate is not None:
        return existing_gate

    try:
        outcome_row = create_pilot_outcome(
            db_session=db_session,
            outcome=validated,
            recorded_by=recorded_by,
            recorded_at=recorded_at,
            commit=False,
        )
        gate = create_reviewed_import_gate(
            db_session=db_session,
            pilot_outcome_id=outcome_row.id,
            imported_by=imported_by,
            imported_at=imported_at,
            commit=False,
        )
        db_session.commit()
        db_session.refresh(gate)
        return gate
    except Exception:
        db_session.rollback()
        raise
