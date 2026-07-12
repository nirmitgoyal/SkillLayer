from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import cast
from uuid import UUID

import pytest
from sqlalchemy import CheckConstraint
from sqlalchemy import delete
from sqlalchemy import Table
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketGenerationCheckpoint
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.trust_packet_generation import _generation_run_for_update_stmt
from onyx.db.trust_packet_generation import claim_generation_run
from onyx.db.trust_packet_generation import create_generation_run
from onyx.db.trust_packet_generation import get_generation_run_by_id
from onyx.db.trust_packet_generation import list_generation_checkpoints
from onyx.db.trust_packet_generation import list_stale_queued_generation_runs
from onyx.db.trust_packet_generation import mark_generation_cancelled
from onyx.db.trust_packet_generation import mark_generation_deadline_exceeded
from onyx.db.trust_packet_generation import mark_generation_failed
from onyx.db.trust_packet_generation import mark_generation_succeeded
from onyx.db.trust_packet_generation import record_generation_checkpoint
from onyx.db.trust_packet_generation import request_generation_cancel
from onyx.skills.trust_packet.jobs import TrustPacketGenerationCheckpointName
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.jobs import TrustPacketRetryClassification

SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
SKILL_SLUG = "refund_eligibility"
ARTIFACT_ROOT = "/tmp/trust-packet/refund_eligibility"
CREATED_BY = "operator@example.com"
NOW = datetime(2026, 5, 18, 12, 0, tzinfo=timezone.utc)


def _check_constraint_sql(table: Table, name: str) -> str:
    matching_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint) and constraint.name == name
    ]
    assert len(matching_constraints) == 1
    return str(matching_constraints[0].sqltext)


def test_locked_generation_run_statement_populates_existing_state() -> None:
    stmt = _generation_run_for_update_stmt(UUID(int=1))

    assert stmt.get_execution_options()["populate_existing"] is True


def test_generation_lifecycle_constraints_track_enum_values() -> None:
    status_sql = _check_constraint_sql(
        cast(Table, TrustPacketGenerationRun.__table__),
        "ck_trust_packet_generation_run_status",
    )
    retry_classification_sql = _check_constraint_sql(
        cast(Table, TrustPacketGenerationRun.__table__),
        "ck_trust_packet_generation_run_retry_classification",
    )

    for status in TrustPacketGenerationStatus:
        assert repr(status.value) in status_sql
    for retry_classification in TrustPacketRetryClassification:
        assert repr(retry_classification.value) in retry_classification_sql
    assert "retry_classification IS NULL" in retry_classification_sql


def test_generation_checkpoint_percent_constraint_limits_progress_range() -> None:
    percent_sql = _check_constraint_sql(
        cast(Table, TrustPacketGenerationCheckpoint.__table__),
        "ck_trust_packet_generation_checkpoint_percent_range",
    )

    assert "percent >= 0" in percent_sql
    assert "percent <= 100" in percent_sql


@pytest.fixture(autouse=True)
def cleanup_generation_runs(
    request: pytest.FixtureRequest,
) -> Generator[None, None, None]:
    if "db_session" not in request.fixturenames:
        yield
        return

    db_session = request.getfixturevalue("db_session")
    yield
    db_session.execute(
        delete(TrustPacketGenerationRun).where(
            TrustPacketGenerationRun.skill_slug == SKILL_SLUG
        )
    )
    db_session.commit()


def _create_run(
    db_session: Session,
    eval_case_ids: tuple[str, ...] = ("refund-late", "refund-food-cold"),
    artifact_version: str = "trust_packet.v1",
) -> TrustPacketGenerationRun:
    return create_generation_run(
        db_session=db_session,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        eval_case_ids=eval_case_ids,
        artifact_version=artifact_version,
        request_payload={"eval_case_ids": list(eval_case_ids)},
        artifact_root=ARTIFACT_ROOT,
        created_by=CREATED_BY,
        now=NOW,
    )


def test_create_generation_run_is_idempotent_by_order_independent_eval_cases(
    db_session: Session,
) -> None:
    first = _create_run(db_session)
    second = _create_run(db_session, ("refund-food-cold", "refund-late"))

    assert second.id == first.id
    assert second.status == TrustPacketGenerationStatus.QUEUED.value


def test_create_generation_run_uses_artifact_version_in_idempotency(
    db_session: Session,
) -> None:
    first = _create_run(db_session, artifact_version="trust_packet.v1")
    second = _create_run(db_session, artifact_version="trust_packet.v2")

    assert second.id != first.id
    assert second.status == TrustPacketGenerationStatus.QUEUED.value


def test_claim_generation_run_sets_lock_and_deadline(db_session: Session) -> None:
    run = _create_run(db_session)

    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )

    assert claimed is not None
    assert claimed.status == TrustPacketGenerationStatus.RUNNING.value
    assert claimed.owner_token == "worker-1"
    assert claimed.lock_expires_at == datetime(
        2026, 5, 18, 12, 0, 30, tzinfo=timezone.utc
    )
    assert claimed.internal_deadline_at == datetime(
        2026, 5, 18, 12, 5, tzinfo=timezone.utc
    )


def test_list_stale_queued_runs_filters_by_age(db_session: Session) -> None:
    run = _create_run(db_session)
    created = run.created_at
    assert created is not None

    # cutoff just after creation -> the queued run is stale (re-drivable).
    stale = list_stale_queued_generation_runs(
        db_session, older_than=created + timedelta(seconds=1)
    )
    assert run.id in {row.id for row in stale}

    # cutoff just before creation -> a still-fresh queued run is excluded, so a
    # run whose message is merely in flight is never re-enqueued.
    fresh = list_stale_queued_generation_runs(
        db_session, older_than=created - timedelta(seconds=1)
    )
    assert run.id not in {row.id for row in fresh}


def test_list_stale_queued_runs_excludes_claimed_runs(db_session: Session) -> None:
    run = _create_run(db_session)
    created = run.created_at
    assert created is not None

    claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )

    # A claimed run (status running, owner_token set) is never wedged, even if
    # old, so it must not be re-enqueued.
    runs = list_stale_queued_generation_runs(
        db_session, older_than=created + timedelta(days=1)
    )
    assert run.id not in {row.id for row in runs}


def test_second_claim_with_fresh_lock_does_not_overwrite_owner(
    db_session: Session,
) -> None:
    run = _create_run(db_session)
    first_claim = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )

    second_claim = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-2",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    persisted = get_generation_run_by_id(db_session, run.id)

    assert first_claim is not None
    assert second_claim is None
    assert persisted is not None
    assert persisted.owner_token == "worker-1"
    assert persisted.status == TrustPacketGenerationStatus.RUNNING.value


def test_checkpoints_are_ordered_and_success_marks_terminal_state(
    db_session: Session,
) -> None:
    run = _create_run(db_session)
    record_generation_checkpoint(
        db_session=db_session,
        run_id=run.id,
        name=TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED,
        message="Loaded approved source snapshot.",
        percent=20,
    )
    record_generation_checkpoint(
        db_session=db_session,
        run_id=run.id,
        name=TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN,
        message="Wrote draft trust-packet artifacts.",
        percent=90,
    )
    db_session.commit()

    checkpoints = list_generation_checkpoints(db_session, run.id)

    assert [checkpoint.name for checkpoint in checkpoints] == [
        TrustPacketGenerationCheckpointName.RUN_CREATED.value,
        TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED.value,
        TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN.value,
    ]

    succeeded = mark_generation_succeeded(
        db_session=db_session,
        run_id=run.id,
        artifact_root=ARTIFACT_ROOT,
        now=NOW,
    )

    assert succeeded is not None
    assert succeeded.status == TrustPacketGenerationStatus.SUCCEEDED.value
    assert succeeded.retry_classification is None
    assert succeeded.owner_token is None
    assert succeeded.lock_expires_at is None
    assert succeeded.artifact_root == ARTIFACT_ROOT


def test_terminal_rows_are_not_rewritten_by_cancel_success_or_fail(
    db_session: Session,
) -> None:
    run = _create_run(db_session)
    succeeded = mark_generation_succeeded(
        db_session=db_session,
        run_id=run.id,
        artifact_root=ARTIFACT_ROOT,
        now=NOW,
    )
    assert succeeded is not None

    cancelled = request_generation_cancel(db_session, run.id, now=NOW)
    second_success = mark_generation_succeeded(
        db_session=db_session,
        run_id=run.id,
        artifact_root="/tmp/rewritten",
        now=NOW,
    )
    failed = mark_generation_failed(
        db_session=db_session,
        run_id=run.id,
        retry_classification=TrustPacketRetryClassification.TERMINAL,
        terminal_error_code="TP_TEST",
        terminal_error_message="should not overwrite",
        now=NOW,
    )
    persisted = get_generation_run_by_id(db_session, run.id)

    assert cancelled is not None
    assert second_success is None
    assert failed is None
    assert persisted is not None
    assert persisted.status == TrustPacketGenerationStatus.SUCCEEDED.value
    assert persisted.cancel_requested_at is None
    assert persisted.terminal_error_code is None
    assert persisted.terminal_error_message is None
    assert persisted.artifact_root == ARTIFACT_ROOT


def test_claimed_run_requires_matching_owner_for_success_or_failure(
    db_session: Session,
) -> None:
    success_run = _create_run(db_session, ("success-case",))
    claimed_success = claim_generation_run(
        db_session=db_session,
        run_id=success_run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    wrong_success = mark_generation_succeeded(
        db_session=db_session,
        run_id=success_run.id,
        artifact_root="/tmp/wrong-owner",
        now=NOW,
        owner_token="worker-2",
    )
    right_success = mark_generation_succeeded(
        db_session=db_session,
        run_id=success_run.id,
        artifact_root=ARTIFACT_ROOT,
        now=NOW,
        owner_token="worker-1",
    )

    assert claimed_success is not None
    assert wrong_success is None
    assert right_success is not None
    assert right_success.status == TrustPacketGenerationStatus.SUCCEEDED.value
    assert right_success.artifact_root == ARTIFACT_ROOT

    failure_run = _create_run(db_session, ("failure-case",))
    claimed_failure = claim_generation_run(
        db_session=db_session,
        run_id=failure_run.id,
        owner_token="worker-3",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    wrong_failure = mark_generation_failed(
        db_session=db_session,
        run_id=failure_run.id,
        retry_classification=TrustPacketRetryClassification.RETRYABLE,
        terminal_error_code="TP_WRONG_OWNER",
        terminal_error_message="wrong owner",
        now=NOW,
        owner_token="worker-4",
    )
    right_failure = mark_generation_failed(
        db_session=db_session,
        run_id=failure_run.id,
        retry_classification=TrustPacketRetryClassification.RETRYABLE,
        terminal_error_code="TP_RETRYABLE",
        terminal_error_message="retry later",
        now=NOW,
        owner_token="worker-3",
    )

    assert claimed_failure is not None
    assert wrong_failure is None
    assert right_failure is not None
    assert right_failure.status == TrustPacketGenerationStatus.FAILED.value
    assert right_failure.retry_classification == (
        TrustPacketRetryClassification.RETRYABLE.value
    )
    assert right_failure.terminal_error_code == "TP_RETRYABLE"


def test_claimed_run_rejects_terminal_mutation_after_lock_expires(
    db_session: Session,
) -> None:
    success_run = _create_run(db_session, ("expired-success-case",))
    claimed_success = claim_generation_run(
        db_session=db_session,
        run_id=success_run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    expired_success = mark_generation_succeeded(
        db_session=db_session,
        run_id=success_run.id,
        artifact_root="/tmp/expired-success",
        now=NOW + timedelta(seconds=31),
        owner_token="worker-1",
    )
    persisted_success = get_generation_run_by_id(db_session, success_run.id)

    assert claimed_success is not None
    assert expired_success is None
    assert persisted_success is not None
    assert persisted_success.status == TrustPacketGenerationStatus.RUNNING.value
    assert persisted_success.owner_token == "worker-1"
    assert persisted_success.artifact_root == ARTIFACT_ROOT

    failure_run = _create_run(db_session, ("expired-failure-case",))
    claimed_failure = claim_generation_run(
        db_session=db_session,
        run_id=failure_run.id,
        owner_token="worker-2",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    expired_failure = mark_generation_failed(
        db_session=db_session,
        run_id=failure_run.id,
        retry_classification=TrustPacketRetryClassification.RETRYABLE,
        terminal_error_code="TP_EXPIRED",
        terminal_error_message="expired lock",
        now=NOW + timedelta(seconds=31),
        owner_token="worker-2",
    )
    persisted_failure = get_generation_run_by_id(db_session, failure_run.id)

    assert claimed_failure is not None
    assert expired_failure is None
    assert persisted_failure is not None
    assert persisted_failure.status == TrustPacketGenerationStatus.RUNNING.value
    assert persisted_failure.owner_token == "worker-2"
    assert persisted_failure.retry_classification is None
    assert persisted_failure.terminal_error_code is None


def test_cancel_requested_run_cannot_be_marked_terminal_by_matching_owner(
    db_session: Session,
) -> None:
    success_run = _create_run(db_session, ("cancelled-success-case",))
    claimed_success = claim_generation_run(
        db_session=db_session,
        run_id=success_run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    cancelled_success = request_generation_cancel(db_session, success_run.id, now=NOW)
    success_after_cancel = mark_generation_succeeded(
        db_session=db_session,
        run_id=success_run.id,
        artifact_root="/tmp/after-cancel",
        now=NOW,
        owner_token="worker-1",
    )
    persisted_success = get_generation_run_by_id(db_session, success_run.id)

    assert claimed_success is not None
    assert cancelled_success is not None
    assert success_after_cancel is None
    assert persisted_success is not None
    assert (
        persisted_success.status == TrustPacketGenerationStatus.CANCEL_REQUESTED.value
    )
    assert persisted_success.owner_token == "worker-1"
    assert persisted_success.artifact_root == ARTIFACT_ROOT

    failure_run = _create_run(db_session, ("cancelled-failure-case",))
    claimed_failure = claim_generation_run(
        db_session=db_session,
        run_id=failure_run.id,
        owner_token="worker-2",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    cancelled_failure = request_generation_cancel(db_session, failure_run.id, now=NOW)
    failure_after_cancel = mark_generation_failed(
        db_session=db_session,
        run_id=failure_run.id,
        retry_classification=TrustPacketRetryClassification.RETRYABLE,
        terminal_error_code="TP_AFTER_CANCEL",
        terminal_error_message="after cancel",
        now=NOW,
        owner_token="worker-2",
    )
    persisted_failure = get_generation_run_by_id(db_session, failure_run.id)

    assert claimed_failure is not None
    assert cancelled_failure is not None
    assert failure_after_cancel is None
    assert persisted_failure is not None
    assert (
        persisted_failure.status == TrustPacketGenerationStatus.CANCEL_REQUESTED.value
    )
    assert persisted_failure.owner_token == "worker-2"
    assert persisted_failure.retry_classification is None
    assert persisted_failure.terminal_error_code is None


def test_cancel_requested_run_can_be_marked_cancelled_by_matching_owner(
    db_session: Session,
) -> None:
    run = _create_run(db_session, ("cancel-terminal-case",))
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    cancelled_request = request_generation_cancel(db_session, run.id, now=NOW)

    wrong_owner = mark_generation_cancelled(
        db_session=db_session,
        run_id=run.id,
        now=NOW,
        owner_token="worker-2",
    )
    right_owner = mark_generation_cancelled(
        db_session=db_session,
        run_id=run.id,
        now=NOW,
        owner_token="worker-1",
    )

    assert claimed is not None
    assert cancelled_request is not None
    assert wrong_owner is None
    assert right_owner is not None
    assert right_owner.status == TrustPacketGenerationStatus.CANCELLED.value
    assert right_owner.terminal_error_code == "TP_GENERATION_CANCELLED"
    assert right_owner.owner_token is None
    assert right_owner.lock_expires_at is None


def test_expired_cancel_requested_run_can_be_marked_cancelled_without_owner(
    db_session: Session,
) -> None:
    run = _create_run(db_session, ("cancel-expired-owner-case",))
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )
    cancelled_request = request_generation_cancel(db_session, run.id, now=NOW)

    cancelled = mark_generation_cancelled(
        db_session=db_session,
        run_id=run.id,
        now=NOW + timedelta(seconds=31),
    )

    assert claimed is not None
    assert cancelled_request is not None
    assert cancelled is not None
    assert cancelled.status == TrustPacketGenerationStatus.CANCELLED.value
    assert cancelled.terminal_error_code == "TP_GENERATION_CANCELLED"
    assert cancelled.owner_token is None
    assert cancelled.lock_expires_at is None


def test_cancel_request_on_unclaimed_run_marks_terminal_cancelled(
    db_session: Session,
) -> None:
    run = _create_run(db_session, ("cancel-unclaimed-case",))

    cancelled = request_generation_cancel(db_session, run.id, now=NOW)

    assert cancelled is not None
    assert cancelled.status == TrustPacketGenerationStatus.CANCELLED.value
    assert cancelled.cancel_requested_at == NOW
    assert cancelled.owner_token is None
    assert cancelled.lock_expires_at is None


def test_deadline_exceeded_uses_matching_owner_and_clears_lock(
    db_session: Session,
) -> None:
    run = _create_run(db_session, ("deadline-case",))
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )

    wrong_owner = mark_generation_deadline_exceeded(
        db_session=db_session,
        run_id=run.id,
        now=NOW,
        owner_token="worker-2",
    )
    right_owner = mark_generation_deadline_exceeded(
        db_session=db_session,
        run_id=run.id,
        now=NOW,
        owner_token="worker-1",
    )

    assert claimed is not None
    assert wrong_owner is None
    assert right_owner is not None
    assert right_owner.status == TrustPacketGenerationStatus.DEADLINE_EXCEEDED.value
    assert right_owner.retry_classification == (
        TrustPacketRetryClassification.RETRYABLE.value
    )
    assert right_owner.terminal_error_code == "TP_GENERATION_DEADLINE_EXCEEDED"
    assert right_owner.owner_token is None
    assert right_owner.lock_expires_at is None


def test_success_after_internal_deadline_is_rejected(
    db_session: Session,
) -> None:
    run = _create_run(db_session, ("success-after-deadline-case",))
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=600,
        internal_deadline_seconds=300,
    )

    success_after_deadline = mark_generation_succeeded(
        db_session=db_session,
        run_id=run.id,
        artifact_root="/tmp/after-deadline",
        now=NOW + timedelta(seconds=301),
        owner_token="worker-1",
    )
    persisted = get_generation_run_by_id(db_session, run.id)

    assert claimed is not None
    assert success_after_deadline is None
    assert persisted is not None
    assert persisted.status == TrustPacketGenerationStatus.RUNNING.value
    assert persisted.artifact_root == ARTIFACT_ROOT


def test_checkpoint_order_uses_workflow_order_before_created_at(
    db_session: Session,
) -> None:
    run = _create_run(db_session)
    record_generation_checkpoint(
        db_session=db_session,
        run_id=run.id,
        name=TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN,
        message="Wrote draft trust-packet artifacts.",
        percent=90,
    )
    record_generation_checkpoint(
        db_session=db_session,
        run_id=run.id,
        name=TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED,
        message="Loaded approved source snapshot.",
        percent=20,
    )
    db_session.query(TrustPacketGenerationCheckpoint).filter(
        TrustPacketGenerationCheckpoint.run_id == run.id,
        TrustPacketGenerationCheckpoint.name
        == TrustPacketGenerationCheckpointName.RUN_CREATED.value,
    ).update(
        {TrustPacketGenerationCheckpoint.created_at: NOW + timedelta(seconds=2)},
        synchronize_session=False,
    )
    db_session.query(TrustPacketGenerationCheckpoint).filter(
        TrustPacketGenerationCheckpoint.run_id == run.id,
        TrustPacketGenerationCheckpoint.name
        == TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN.value,
    ).update(
        {TrustPacketGenerationCheckpoint.created_at: NOW},
        synchronize_session=False,
    )
    db_session.query(TrustPacketGenerationCheckpoint).filter(
        TrustPacketGenerationCheckpoint.run_id == run.id,
        TrustPacketGenerationCheckpoint.name
        == TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED.value,
    ).update(
        {TrustPacketGenerationCheckpoint.created_at: NOW + timedelta(seconds=1)},
        synchronize_session=False,
    )
    db_session.commit()

    checkpoints = list_generation_checkpoints(db_session, run.id)

    assert [checkpoint.name for checkpoint in checkpoints] == [
        TrustPacketGenerationCheckpointName.RUN_CREATED.value,
        TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED.value,
        TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN.value,
    ]


def test_request_generation_cancel_persists_cancel_requested_status(
    db_session: Session,
) -> None:
    run = _create_run(db_session)
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run.id,
        owner_token="worker-1",
        now=NOW,
        lock_seconds=30,
        internal_deadline_seconds=300,
    )

    cancelled = request_generation_cancel(db_session, run.id, now=NOW)

    assert claimed is not None
    assert cancelled is not None
    assert cancelled.status == TrustPacketGenerationStatus.CANCEL_REQUESTED.value
    assert cancelled.cancel_requested_at == NOW


def test_get_generation_run_by_id_returns_none_for_unknown_uuid(
    db_session: Session,
) -> None:
    assert get_generation_run_by_id(db_session, UUID(int=1)) is None
