from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import Delete
from sqlalchemy.sql.dml import Update

from onyx.db.models import CandidateSkill
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketPilotOutcome
from onyx.db.models import TrustPacketProjectionCache
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.candidate_state import RESETTABLE_CANDIDATE_STATUSES


@dataclass(frozen=True)
class TrustPacketSkillDeleteResult:
    projection_cache_deleted: int
    pilot_outcomes_deleted: int
    generation_runs_deleted: int
    candidates_reset: int

    @property
    def deleted_any(self) -> bool:
        return (
            self.projection_cache_deleted
            + self.pilot_outcomes_deleted
            + self.generation_runs_deleted
            + self.candidates_reset
        ) > 0


def delete_trust_packet_skill(
    db_session: Session,
    *,
    skill_slug: str,
) -> TrustPacketSkillDeleteResult:
    """Stage trust-packet skill row deletes; caller owns commit or rollback.

    Returned row counts describe staged deletes in the current transaction and do
    not imply persistence until the caller commits. Deletes are ordered from
    dependent rows to generation runs to satisfy foreign-key constraints, followed
    by a trailing reset of any linked non-dismissed candidates so the deleted
    skill's suggestion resurfaces. The caller's commit can still raise
    IntegrityError if another FK constraint rejects the staged deletes.
    """
    projection_cache_deleted = _execute_write_count(
        db_session,
        delete(TrustPacketProjectionCache).where(
            TrustPacketProjectionCache.skill_slug == skill_slug
        ),
    )
    pilot_outcomes_deleted = _execute_write_count(
        db_session,
        delete(TrustPacketPilotOutcome).where(
            TrustPacketPilotOutcome.skill_slug == skill_slug
        ),
    )
    generation_runs_deleted = _execute_write_count(
        db_session,
        delete(TrustPacketGenerationRun).where(
            TrustPacketGenerationRun.skill_slug == skill_slug
        ),
    )

    # Resurface the deleted skill's suggestion: reset its non-dismissed candidates
    # back to DETECTED, clearing the now-dangling lifecycle pointers. Restricted to
    # the resettable states so the bulk write is valid by construction (mirrors
    # reset_candidate_status). Dismissed candidates stay dismissed. Runs after the
    # generation-run delete and sets generation_run_id=NULL, so it has no FK
    # dependency on those rows.
    resettable = tuple(status.value for status in RESETTABLE_CANDIDATE_STATUSES)
    candidates_reset = _execute_write_count(
        db_session,
        update(CandidateSkill)
        .where(CandidateSkill.skill_slug == skill_slug)
        .where(CandidateSkill.dismissed_at.is_(None))
        .where(CandidateSkill.status.in_(resettable))
        .values(
            status=CandidateSkillStatus.DETECTED.value,
            status_updated_at=func.now(),
            generation_run_id=None,
            source_bundle_hash=None,
            pr_url=None,
        ),
    )

    return TrustPacketSkillDeleteResult(
        projection_cache_deleted=projection_cache_deleted,
        pilot_outcomes_deleted=pilot_outcomes_deleted,
        generation_runs_deleted=generation_runs_deleted,
        candidates_reset=candidates_reset,
    )


def _execute_write_count(db_session: Session, statement: Delete | Update) -> int:
    result = cast(CursorResult[object], db_session.execute(statement))
    return result.rowcount or 0
