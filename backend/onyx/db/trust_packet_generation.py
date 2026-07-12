from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import case
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from onyx.db.models import TrustPacketGenerationCheckpoint
from onyx.db.models import TrustPacketGenerationRun
from onyx.skills.trust_packet.jobs import can_claim_generation_lock
from onyx.skills.trust_packet.jobs import derive_generation_idempotency_key
from onyx.skills.trust_packet.jobs import is_terminal_generation_status
from onyx.skills.trust_packet.jobs import TERMINAL_GENERATION_STATUSES
from onyx.skills.trust_packet.jobs import TrustPacketGenerationCheckpointName
from onyx.skills.trust_packet.jobs import TrustPacketGenerationState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.jobs import TrustPacketRetryClassification

CHECKPOINT_WORKFLOW_ORDER = {
    name.value: index for index, name in enumerate(TrustPacketGenerationCheckpointName)
}
TERMINAL_MUTATION_BLOCKED_STATUSES = {
    TrustPacketGenerationStatus.CANCEL_REQUESTED,
    *TERMINAL_GENERATION_STATUSES,
}


def get_generation_run_by_id(
    db_session: Session,
    run_id: UUID,
) -> TrustPacketGenerationRun | None:
    stmt = (
        select(TrustPacketGenerationRun)
        .where(TrustPacketGenerationRun.id == run_id)
        .options(selectinload(TrustPacketGenerationRun.checkpoints))
    )
    return db_session.scalar(stmt)


def get_generation_run_by_idempotency_key(
    db_session: Session,
    idempotency_key: str,
) -> TrustPacketGenerationRun | None:
    stmt = (
        select(TrustPacketGenerationRun)
        .where(TrustPacketGenerationRun.idempotency_key == idempotency_key)
        .options(selectinload(TrustPacketGenerationRun.checkpoints))
    )
    return db_session.scalar(stmt)


def list_latest_generation_runs(
    db_session: Session,
) -> list[TrustPacketGenerationRun]:
    effective_timestamp = case(
        (
            TrustPacketGenerationRun.updated_at.is_not(None),
            TrustPacketGenerationRun.updated_at,
        ),
        else_=TrustPacketGenerationRun.created_at,
    )
    ranked_number = (
        func.row_number()
        .over(
            partition_by=TrustPacketGenerationRun.skill_slug,
            order_by=(
                effective_timestamp.desc(),
                TrustPacketGenerationRun.id.desc(),
            ),
        )
        .label("row_number")
    )
    ranked = select(TrustPacketGenerationRun, ranked_number).subquery()
    ranked_run = aliased(TrustPacketGenerationRun, ranked)
    stmt = (
        select(ranked_run)
        .where(ranked.c.row_number == 1)
        .order_by(ranked_run.skill_slug.asc())
    )
    return list(db_session.scalars(stmt).all())


def list_stale_queued_generation_runs(
    db_session: Session,
    *,
    older_than: datetime,
) -> list[TrustPacketGenerationRun]:
    """Queued runs created at/before ``older_than`` that were never claimed
    (``owner_token IS NULL``). These are wedged: ``create_generation_run``
    commits the row ``queued`` *before* the Celery message is published, so a
    lost/failed publish leaves the row queued forever — nothing else re-drives
    it. The reconcile sweep re-enqueues these; ``claim_generation_run`` keeps
    the re-enqueue idempotent (a second message can't double-run a claimed run).
    """
    stmt = select(TrustPacketGenerationRun).where(
        TrustPacketGenerationRun.status == TrustPacketGenerationStatus.QUEUED.value,
        TrustPacketGenerationRun.owner_token.is_(None),
        TrustPacketGenerationRun.created_at <= older_than,
    )
    return list(db_session.scalars(stmt).all())


def _generation_run_for_update_stmt(
    run_id: UUID,
) -> Select[tuple[TrustPacketGenerationRun]]:
    return (
        select(TrustPacketGenerationRun)
        .where(TrustPacketGenerationRun.id == run_id)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )


def _get_generation_run_for_update(
    db_session: Session,
    run_id: UUID,
) -> TrustPacketGenerationRun | None:
    return db_session.scalar(_generation_run_for_update_stmt(run_id))


def create_generation_run(
    *,
    db_session: Session,
    skill_slug: str,
    source_bundle_hash: str,
    eval_case_ids: Iterable[str],
    artifact_version: str = "trust_packet.v1",
    request_payload: dict[str, Any],
    artifact_root: str,
    created_by: str,
    now: datetime,
) -> TrustPacketGenerationRun:
    idempotency_key = derive_generation_idempotency_key(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        eval_case_ids=eval_case_ids,
        artifact_version=artifact_version,
    )
    existing = get_generation_run_by_idempotency_key(db_session, idempotency_key)
    if existing is not None:
        return existing

    row = TrustPacketGenerationRun(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        idempotency_key=idempotency_key,
        status=TrustPacketGenerationStatus.QUEUED.value,
        request_payload=request_payload,
        artifact_root=artifact_root,
        created_by=created_by,
        updated_at=now,
    )
    db_session.add(row)
    try:
        db_session.flush()
    except IntegrityError:
        db_session.rollback()
        existing_after_race = get_generation_run_by_idempotency_key(
            db_session, idempotency_key
        )
        if existing_after_race is not None:
            return existing_after_race
        raise

    record_generation_checkpoint(
        db_session=db_session,
        run_id=row.id,
        name=TrustPacketGenerationCheckpointName.RUN_CREATED,
        message="Queued draft trust-packet generation.",
        percent=5,
    )
    db_session.commit()

    created = get_generation_run_by_id(db_session, row.id)
    if created is None:
        raise ValueError(f"Generation run with id {row.id} was not found after commit")
    return created


def claim_generation_run(
    *,
    db_session: Session,
    run_id: UUID,
    owner_token: str,
    now: datetime,
    lock_seconds: int,
    internal_deadline_seconds: int,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None

    state = TrustPacketGenerationState(
        idempotency_key=row.idempotency_key,
        status=TrustPacketGenerationStatus(row.status),
        lock_expires_at=row.lock_expires_at,
        internal_deadline_at=row.internal_deadline_at,
        cancel_requested_at=row.cancel_requested_at,
    )
    if not can_claim_generation_lock(state, now=now):
        db_session.commit()
        return None

    row.status = TrustPacketGenerationStatus.RUNNING.value
    row.owner_token = owner_token
    row.lock_expires_at = now + timedelta(seconds=lock_seconds)
    if row.internal_deadline_at is None:
        row.internal_deadline_at = now + timedelta(seconds=internal_deadline_seconds)
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def requeue_terminal_generation_run(
    *,
    db_session: Session,
    run_id: UUID,
    now: datetime,
) -> TrustPacketGenerationRun | None:
    """Reset a terminal generation run back to QUEUED so it can be re-claimed.

    Manual FAILED-candidate retry re-resolves the same unchanged evidence, which
    derives an identical idempotency key; ``create_generation_run`` then returns
    the existing terminal run as-is. Without this reset the run stays terminal,
    ``can_claim_generation_lock`` refuses it, and the re-enqueued Celery task
    no-ops — the retry silently never regenerates. Non-terminal runs are left
    untouched (just releasing the SELECT-FOR-UPDATE lock)."""
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None

    if not is_terminal_generation_status(TrustPacketGenerationStatus(row.status)):
        db_session.commit()
        return row

    row.status = TrustPacketGenerationStatus.QUEUED.value
    row.retry_classification = None
    row.owner_token = None
    row.lock_expires_at = None
    row.internal_deadline_at = None
    row.cancel_requested_at = None
    row.terminal_error_code = None
    row.terminal_error_message = None
    row.updated_at = now
    record_generation_checkpoint(
        db_session=db_session,
        run_id=row.id,
        name=TrustPacketGenerationCheckpointName.RUN_CREATED,
        message="Re-queued draft trust-packet generation after manual retry.",
        percent=5,
    )
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def request_generation_cancel(
    db_session: Session,
    run_id: UUID,
    *,
    now: datetime,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None
    if is_terminal_generation_status(TrustPacketGenerationStatus(row.status)):
        db_session.commit()
        return row

    if (
        row.owner_token is None
        or row.lock_expires_at is None
        or row.lock_expires_at <= now
    ):
        row.status = TrustPacketGenerationStatus.CANCELLED.value
        row.retry_classification = None
        row.terminal_error_code = "TP_GENERATION_CANCELLED"
        row.terminal_error_message = "Draft trust-packet generation was cancelled."
        row.owner_token = None
        row.lock_expires_at = None
    else:
        row.status = TrustPacketGenerationStatus.CANCEL_REQUESTED.value
    row.cancel_requested_at = now
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def record_generation_checkpoint(
    *,
    db_session: Session,
    run_id: UUID,
    name: TrustPacketGenerationCheckpointName,
    message: str,
    percent: int,
) -> TrustPacketGenerationCheckpoint:
    checkpoint = TrustPacketGenerationCheckpoint(
        run_id=run_id,
        name=name.value,
        message=message,
        percent=percent,
    )
    db_session.add(checkpoint)
    db_session.flush()
    return checkpoint


def list_generation_checkpoints(
    db_session: Session,
    run_id: UUID,
) -> list[TrustPacketGenerationCheckpoint]:
    workflow_order = case(
        CHECKPOINT_WORKFLOW_ORDER,
        value=TrustPacketGenerationCheckpoint.name,
        else_=len(CHECKPOINT_WORKFLOW_ORDER),
    )
    stmt = (
        select(TrustPacketGenerationCheckpoint)
        .where(TrustPacketGenerationCheckpoint.run_id == run_id)
        .order_by(
            workflow_order.asc(),
            TrustPacketGenerationCheckpoint.created_at.asc(),
            TrustPacketGenerationCheckpoint.id.asc(),
        )
    )
    return list(db_session.scalars(stmt).all())


def _can_mark_terminal_status(
    row: TrustPacketGenerationRun,
    owner_token: str | None,
    now: datetime,
) -> bool:
    if TrustPacketGenerationStatus(row.status) in TERMINAL_MUTATION_BLOCKED_STATUSES:
        return False
    if row.owner_token is not None:
        if row.owner_token != owner_token:
            return False
        if row.lock_expires_at is None or row.lock_expires_at <= now:
            return False
    return True


def mark_generation_cancelled(
    *,
    db_session: Session,
    run_id: UUID,
    now: datetime,
    owner_token: str | None = None,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None

    current_status = TrustPacketGenerationStatus(row.status)
    if current_status == TrustPacketGenerationStatus.CANCELLED:
        db_session.commit()
        return row
    if current_status in TERMINAL_GENERATION_STATUSES:
        db_session.commit()
        return None
    if row.cancel_requested_at is None and current_status != (
        TrustPacketGenerationStatus.CANCEL_REQUESTED
    ):
        db_session.commit()
        return None
    if row.owner_token is not None:
        if row.lock_expires_at is None:
            db_session.commit()
            return None
        if row.lock_expires_at > now and row.owner_token != owner_token:
            db_session.commit()
            return None

    row.status = TrustPacketGenerationStatus.CANCELLED.value
    row.retry_classification = None
    row.terminal_error_code = "TP_GENERATION_CANCELLED"
    row.terminal_error_message = "Draft trust-packet generation was cancelled."
    row.owner_token = None
    row.lock_expires_at = None
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def mark_generation_deadline_exceeded(
    *,
    db_session: Session,
    run_id: UUID,
    now: datetime,
    owner_token: str | None = None,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None
    if not _can_mark_terminal_status(row, owner_token, now):
        db_session.commit()
        return None

    row.status = TrustPacketGenerationStatus.DEADLINE_EXCEEDED.value
    row.retry_classification = TrustPacketRetryClassification.RETRYABLE.value
    row.terminal_error_code = "TP_GENERATION_DEADLINE_EXCEEDED"
    row.terminal_error_message = (
        "Draft trust-packet generation exceeded its internal deadline."
    )
    row.owner_token = None
    row.lock_expires_at = None
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def mark_generation_succeeded(
    *,
    db_session: Session,
    run_id: UUID,
    artifact_root: str,
    now: datetime,
    owner_token: str | None = None,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None
    if not _can_mark_terminal_status(row, owner_token, now):
        db_session.commit()
        return None
    if row.internal_deadline_at is not None and row.internal_deadline_at <= now:
        db_session.commit()
        return None

    row.status = TrustPacketGenerationStatus.SUCCEEDED.value
    row.retry_classification = None
    row.owner_token = None
    row.lock_expires_at = None
    row.artifact_root = artifact_root
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)


def mark_generation_failed(
    *,
    db_session: Session,
    run_id: UUID,
    retry_classification: TrustPacketRetryClassification,
    terminal_error_code: str,
    terminal_error_message: str,
    now: datetime,
    owner_token: str | None = None,
) -> TrustPacketGenerationRun | None:
    row = _get_generation_run_for_update(db_session, run_id)
    if row is None:
        db_session.rollback()
        return None
    if not _can_mark_terminal_status(row, owner_token, now):
        db_session.commit()
        return None

    row.status = TrustPacketGenerationStatus.FAILED.value
    row.retry_classification = retry_classification.value
    row.terminal_error_code = terminal_error_code
    row.terminal_error_message = terminal_error_message
    row.owner_token = None
    row.lock_expires_at = None
    row.updated_at = now
    db_session.commit()

    return get_generation_run_by_id(db_session, run_id)
