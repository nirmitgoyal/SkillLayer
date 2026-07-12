from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from uuid import UUID

import pytest
from sqlalchemy import delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from onyx.db.models import Skill
from onyx.db.models import TrustPacketPilotOutcome
from onyx.db.models import TrustPacketReviewedImportGate
from onyx.db.trust_packet_pilot_outcome import create_pilot_outcome
from onyx.db.trust_packet_pilot_outcome import create_reviewed_import_gate
from onyx.db.trust_packet_pilot_outcome import create_verified_reviewed_import_gate
from onyx.db.trust_packet_pilot_outcome import get_latest_pilot_outcome
from onyx.db.trust_packet_pilot_outcome import get_reviewed_import_gate
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.pilot_outcome import PilotOutcomeEvidence

SKILL_SLUG = "refund_eligibility"
SEND_DISCOUNT_SKILL_SLUG = "send_discount_offer"
SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
PR_URL = "https://github.com/swish/agent-skills/pull/17"
PR_HEAD_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
NOW = datetime(2026, 5, 20, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def cleanup_rows(db_session: Session) -> Generator[None, None, None]:
    _delete_rows(db_session)
    yield
    _delete_rows(db_session)


def test_create_and_fetch_latest_pilot_outcome(db_session: Session) -> None:
    outcome = _outcome()

    created = create_pilot_outcome(
        db_session=db_session,
        outcome=outcome,
        recorded_by="operator@example.com",
        recorded_at=NOW,
    )
    fetched = get_latest_pilot_outcome(db_session, SKILL_SLUG)

    assert fetched is not None
    assert created.id == fetched.id
    assert fetched.skill_slug == SKILL_SLUG
    assert fetched.source_bundle_hash == SOURCE_BUNDLE_HASH
    assert fetched.runtime_profile == "elevenlabs"
    assert fetched.runtime_test_owner == "swish"
    assert fetched.runtime_test_status == "passed"


def test_get_latest_pilot_outcome_orders_by_recorded_created_and_id(
    db_session: Session,
) -> None:
    low_id = UUID("00000000-0000-0000-0000-000000000001")
    high_id = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
    expected_id = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
    latest_recorded_at = NOW + timedelta(minutes=2)
    latest_created_at = NOW + timedelta(minutes=5)

    db_session.add_all(
        [
            _outcome_row(
                id=UUID("cccccccc-cccc-cccc-cccc-cccccccccccc"),
                recorded_at=NOW + timedelta(minutes=1),
                created_at=NOW + timedelta(days=1),
            ),
            _outcome_row(
                id=high_id,
                recorded_at=latest_recorded_at,
                created_at=latest_created_at - timedelta(minutes=1),
            ),
            _outcome_row(
                id=low_id,
                recorded_at=latest_recorded_at,
                created_at=latest_created_at,
            ),
            _outcome_row(
                id=expected_id,
                recorded_at=latest_recorded_at,
                created_at=latest_created_at,
            ),
        ]
    )
    db_session.commit()

    fetched = get_latest_pilot_outcome(db_session, SKILL_SLUG)

    assert fetched is not None
    assert fetched.id == expected_id


def test_create_reviewed_import_gate_requires_import_eligible_outcome(
    db_session: Session,
) -> None:
    outcome = _outcome()

    created = create_pilot_outcome(
        db_session=db_session,
        outcome=outcome,
        recorded_by="operator@example.com",
        recorded_at=NOW,
    )
    gate = create_reviewed_import_gate(
        db_session=db_session,
        pilot_outcome_id=created.id,
        imported_by="operator@example.com",
        imported_at=NOW,
    )
    fetched_gate = get_reviewed_import_gate(
        db_session,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
    )

    assert fetched_gate is not None
    assert gate.id == fetched_gate.id
    assert fetched_gate.installable_skill_slug == "refund-eligibility"


def test_create_reviewed_import_gate_returns_existing_gate(
    db_session: Session,
) -> None:
    outcome = _outcome()
    original_imported_at = NOW
    duplicate_imported_at = NOW + timedelta(hours=1)

    created = create_pilot_outcome(
        db_session=db_session,
        outcome=outcome,
        recorded_by="operator@example.com",
        recorded_at=NOW,
    )
    first_gate = create_reviewed_import_gate(
        db_session=db_session,
        pilot_outcome_id=created.id,
        imported_by="operator@example.com",
        imported_at=original_imported_at,
    )
    second_gate = create_reviewed_import_gate(
        db_session=db_session,
        pilot_outcome_id=created.id,
        imported_by="other@example.com",
        imported_at=duplicate_imported_at,
    )

    assert second_gate.id == first_gate.id
    assert second_gate.imported_by == "operator@example.com"
    assert second_gate.imported_at == original_imported_at


def test_reviewed_import_gate_blocks_rejected_outcome(db_session: Session) -> None:
    outcome = _outcome(
        reviewer_decision="rejected",
        github_merge_state="closed_unmerged",
        blocker_state="blocked",
        runtime_test_status="blocked",
        runtime_test_notes="Reviewer rejected the PR while blockers remained.",
    )

    created = create_pilot_outcome(
        db_session=db_session,
        outcome=outcome,
        recorded_by="operator@example.com",
        recorded_at=NOW,
    )
    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        create_reviewed_import_gate(
            db_session=db_session,
            pilot_outcome_id=created.id,
            imported_by="operator@example.com",
            imported_at=NOW,
        )


def test_create_verified_reviewed_import_gate_is_idempotent_and_does_not_create_skill(
    db_session: Session,
) -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {
            "skill_slug": SEND_DISCOUNT_SKILL_SLUG,
            "source_bundle_hash": "sha256:" + "8" * 64,
            "pr_url": "https://github.com/parthgupta812/Skills/pull/21",
            "pr_head_sha": "a" * 40,
            "validated_head_sha": "a" * 40,
            "check_status": "passed",
            "reviewer_email": "techlead@example.com",
            "reviewer_decision": "merged",
            "github_merge_state": "merged",
            "blocker_state": "none",
            "runtime_profile": "whatsapp",
            "runtime_test_status": "passed",
            "runtime_test_owner": "runtime-owner@example.com",
            "runtime_test_notes": "Server verified reviewed/import evidence.",
        }
    )
    now = datetime(2026, 5, 24, 12, 0, tzinfo=timezone.utc)

    first_gate = create_verified_reviewed_import_gate(
        db_session=db_session,
        outcome=outcome,
        recorded_by="admin@example.com",
        recorded_at=now,
        imported_by="admin@example.com",
        imported_at=now,
    )
    second_gate = create_verified_reviewed_import_gate(
        db_session=db_session,
        outcome=outcome,
        recorded_by="admin@example.com",
        recorded_at=now,
        imported_by="admin@example.com",
        imported_at=now,
    )

    assert second_gate.id == first_gate.id
    outcome_rows = db_session.scalars(
        select(TrustPacketPilotOutcome).where(
            TrustPacketPilotOutcome.skill_slug == SEND_DISCOUNT_SKILL_SLUG,
            TrustPacketPilotOutcome.source_bundle_hash == outcome.source_bundle_hash,
        )
    ).all()
    assert len(outcome_rows) == 1
    skill = db_session.scalar(select(Skill).where(Skill.slug == "send-discount-offer"))
    assert skill is None


def test_create_verified_reviewed_import_gate_does_not_persist_blocked_outcome(
    db_session: Session,
) -> None:
    outcome = _outcome(
        source_bundle_hash="sha256:" + "9" * 64,
        reviewer_decision="rejected",
        github_merge_state="closed_unmerged",
        blocker_state="blocked",
        runtime_test_status="blocked",
        runtime_test_notes="Reviewer rejected the PR while blockers remained.",
    )

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        create_verified_reviewed_import_gate(
            db_session=db_session,
            outcome=outcome,
            recorded_by="operator@example.com",
            recorded_at=NOW,
            imported_by="operator@example.com",
            imported_at=NOW,
        )

    outcome_rows = db_session.scalars(
        select(TrustPacketPilotOutcome).where(
            TrustPacketPilotOutcome.skill_slug == SKILL_SLUG,
            TrustPacketPilotOutcome.source_bundle_hash == outcome.source_bundle_hash,
        )
    ).all()
    assert len(outcome_rows) == 0


def _outcome(**overrides: object) -> PilotOutcomeEvidence:
    payload: dict[str, object] = {
        "skill_slug": SKILL_SLUG,
        "source_bundle_hash": SOURCE_BUNDLE_HASH,
        "pr_url": PR_URL,
        "pr_head_sha": PR_HEAD_SHA,
        "validated_head_sha": PR_HEAD_SHA,
        "check_status": "passed",
        "reviewer_email": "techlead@swish.example",
        "reviewer_decision": "merged",
        "github_merge_state": "merged",
        "blocker_state": "none",
        "runtime_profile": "elevenlabs",
        "runtime_test_status": "passed",
        "runtime_test_owner": "swish",
        "runtime_test_notes": "Swish ran the five approved pilot cases in ElevenLabs.",
    }
    payload.update(overrides)
    return PilotOutcomeEvidence.model_validate(payload)


def _outcome_row(
    *,
    id: UUID,
    recorded_at: datetime,
    created_at: datetime,
) -> TrustPacketPilotOutcome:
    outcome = _outcome()
    return TrustPacketPilotOutcome(
        id=id,
        skill_slug=outcome.skill_slug,
        source_bundle_hash=_source_bundle_hash_for_id(id),
        pr_url=outcome.pr_url,
        pr_head_sha=outcome.pr_head_sha,
        validated_head_sha=outcome.validated_head_sha,
        check_status=outcome.check_status.value,
        reviewer_email=outcome.reviewer_email,
        reviewer_decision=outcome.reviewer_decision.value,
        github_merge_state=outcome.github_merge_state.value,
        blocker_state=outcome.blocker_state.value,
        runtime_profile=outcome.runtime_profile,
        runtime_test_status=outcome.runtime_test_status.value,
        runtime_test_owner=outcome.runtime_test_owner,
        runtime_test_notes=outcome.runtime_test_notes,
        recorded_by="operator@example.com",
        recorded_at=recorded_at,
        created_at=created_at,
    )


def _source_bundle_hash_for_id(id: UUID) -> str:
    return f"sha256:{id.hex}{id.hex}"


def _delete_rows(db_session: Session) -> None:
    db_session.execute(
        delete(TrustPacketReviewedImportGate).where(
            TrustPacketReviewedImportGate.skill_slug.in_(
                {SKILL_SLUG, SEND_DISCOUNT_SKILL_SLUG}
            )
        )
    )
    db_session.execute(
        delete(TrustPacketPilotOutcome).where(
            TrustPacketPilotOutcome.skill_slug.in_(
                {SKILL_SLUG, SEND_DISCOUNT_SKILL_SLUG}
            )
        )
    )
    db_session.commit()
