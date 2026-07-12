from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from datetime import timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketSourceSnapshot
from onyx.db.models import TrustPacketSourceSnapshotEntry
from onyx.db.trust_packet_source_snapshot import create_source_snapshot
from onyx.db.trust_packet_source_snapshot import get_approved_source_snapshot_by_hash
from onyx.db.trust_packet_source_snapshot import get_or_create_source_snapshot
from onyx.db.trust_packet_source_snapshot import get_source_snapshot_by_hash
from onyx.db.trust_packet_source_snapshot import get_source_snapshot_document_ids
from onyx.db.trust_packet_source_snapshot import source_snapshot_from_row
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry

pytestmark = pytest.mark.usefixtures("snapshot_cleanup")


@pytest.fixture
def snapshot_cleanup(db_session: Session) -> Generator[None, None, None]:
    try:
        yield
    finally:
        db_session.rollback()
        db_session.query(TrustPacketSourceSnapshot).filter(
            TrustPacketSourceSnapshot.skill_slug.in_(
                ("refund_eligibility", "send_discount_offer")
            )
        ).delete(synchronize_session="fetch")
        db_session.commit()


def _snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_notion_refund_policy",
                source_type=SourceType.NOTION,
                tenant_id="tenant_swish",
                connector_id=11,
                credential_id=22,
                document_id="notion://refund-policy",
                chunk_id=3,
                chunk_version="2026-05-18T00:00:00Z",
                content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                acl_snapshot=("group:swish-support",),
                allowed_data_points=("refund window", "duplicate payment"),
                approved_excerpt="Refunds are available within 24 hours.",
                approved_excerpt_hash="sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                approved_by="lead@swish.example",
                approved_at="2026-05-18T00:00:00Z",
            ),
        ),
    )


def _slack_snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="lead@swish.example",
        approved_at="2026-05-19T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_slack_discount_policy",
                source_type=SourceType.SLACK,
                tenant_id="tenant_swish",
                connector_id=33,
                credential_id=44,
                document_id="slack://channel/C123MARKETING/p1716200000000100",
                chunk_id=7,
                chunk_version="2026-05-19T00:00:00Z",
                content_hash="sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
                acl_snapshot=("group:swish-marketing",),
                allowed_data_points=("offer copy", "discount guardrails"),
                approved_excerpt="Share the 10% code only after opt-in confirmation.",
                approved_excerpt_hash="sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
                approved_by="lead@swish.example",
                approved_at="2026-05-19T00:00:00Z",
                source_metadata={
                    "channel_id": "C123MARKETING",
                    "message_ts": "1716200000.000100",
                    "thread_ts": "1716200000.000100",
                    "disclosure_status": "allow",
                    "author_user_id": "U123",
                    "author_display_name": "Ada",
                    "is_ephemeral": False,
                    "matched_keywords": ["discount", "promo"],
                },
            ),
        ),
    )


def _parse_utc_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def test_create_and_fetch_source_snapshot(
    db_session: Session,
) -> None:
    snapshot = _snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash

    created = create_source_snapshot(db_session, snapshot)
    fetched = get_source_snapshot_by_hash(db_session, snapshot_hash)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.source_bundle_hash == snapshot_hash
    assert len(fetched.entries) == 1
    assert fetched.entries[0].document_id == "notion://refund-policy"
    assert fetched.entries[0].allowed_data_points == [
        "refund window",
        "duplicate payment",
    ]


def test_create_source_snapshot_rejects_missing_snapshot_hash(
    db_session: Session,
) -> None:
    snapshot = _snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash
    object.__setattr__(snapshot, "snapshot_hash", None)

    with pytest.raises(ValueError, match="must include a snapshot_hash"):
        create_source_snapshot(db_session, snapshot)

    assert get_source_snapshot_by_hash(db_session, snapshot_hash) is None


def test_create_source_snapshot_requires_post_commit_fetch(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = _snapshot()

    def _missing_snapshot(
        _db_session: Session,
        _source_bundle_hash: str,
    ) -> None:
        return None

    monkeypatch.setattr(
        "onyx.db.trust_packet_source_snapshot.get_source_snapshot_by_hash",
        _missing_snapshot,
    )

    with pytest.raises(ValueError, match="was not found after commit"):
        create_source_snapshot(db_session, snapshot)


def test_get_source_snapshot_document_ids(
    db_session: Session,
) -> None:
    snapshot = _snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash
    create_source_snapshot(db_session, snapshot)

    assert get_source_snapshot_document_ids(db_session, snapshot_hash) == (
        "notion://refund-policy",
    )


def test_create_and_fetch_source_snapshot_persists_slack_source_metadata(
    db_session: Session,
) -> None:
    snapshot = _slack_snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash

    created = create_source_snapshot(db_session, snapshot)
    fetched = get_source_snapshot_by_hash(db_session, snapshot_hash)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.entries[0].source_metadata == {
        "channel_id": "C123MARKETING",
        "message_ts": "1716200000.000100",
        "thread_ts": "1716200000.000100",
        "disclosure_status": "allow",
        "author_user_id": "U123",
        "author_display_name": "Ada",
        "is_ephemeral": False,
        "matched_keywords": ["discount", "promo"],
    }


def test_source_snapshot_from_row_rehydrates_approved_source_snapshot(
    db_session: Session,
) -> None:
    snapshot = _slack_snapshot()
    created = create_source_snapshot(db_session, snapshot)

    rehydrated = source_snapshot_from_row(created)

    assert rehydrated == snapshot


def test_source_snapshot_from_row_rejects_stored_hash_mismatch() -> None:
    snapshot = _slack_snapshot()
    entry = snapshot.entries[0]
    row = TrustPacketSourceSnapshot(
        id=uuid4(),
        skill_slug=snapshot.skill_slug,
        source_bundle_hash="sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
        approved_by=snapshot.approved_by,
        approved_at=_parse_utc_datetime(snapshot.approved_at),
    )
    row.entries = [
        TrustPacketSourceSnapshotEntry(
            id=uuid4(),
            snapshot_id=row.id,
            source_id=entry.source_id,
            source_type=entry.source_type.value,
            tenant_id=entry.tenant_id,
            connector_id=entry.connector_id,
            credential_id=entry.credential_id,
            document_id=entry.document_id,
            chunk_id=entry.chunk_id,
            chunk_version=entry.chunk_version,
            content_hash=entry.content_hash,
            acl_snapshot=list(entry.acl_snapshot),
            allowed_data_points=list(entry.allowed_data_points),
            approved_excerpt=entry.approved_excerpt,
            approved_excerpt_hash=entry.approved_excerpt_hash,
            approved_by=entry.approved_by,
            approved_at=_parse_utc_datetime(entry.approved_at),
            source_metadata=dict(entry.source_metadata),
        )
    ]

    with pytest.raises(ValueError, match="snapshot_hash does not match"):
        source_snapshot_from_row(row)


def test_get_approved_source_snapshot_by_hash_is_skill_slug_scoped(
    db_session: Session,
) -> None:
    snapshot = _slack_snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash
    create_source_snapshot(db_session, snapshot)

    fetched = get_approved_source_snapshot_by_hash(
        db_session,
        skill_slug="send_discount_offer",
        source_bundle_hash=snapshot_hash,
    )

    assert fetched == snapshot
    assert (
        get_approved_source_snapshot_by_hash(
            db_session,
            skill_slug="refund_eligibility",
            source_bundle_hash=snapshot_hash,
        )
        is None
    )


def test_get_or_create_source_snapshot_is_idempotent(
    db_session: Session,
) -> None:
    snapshot = _slack_snapshot()
    assert snapshot.snapshot_hash is not None
    snapshot_hash = snapshot.snapshot_hash

    created, was_created = get_or_create_source_snapshot(db_session, snapshot)
    fetched, was_fetched_created = get_or_create_source_snapshot(db_session, snapshot)
    persisted = get_source_snapshot_by_hash(db_session, snapshot_hash)

    assert persisted is not None
    assert was_created is True
    assert was_fetched_created is False
    assert created.id == fetched.id == persisted.id
    assert len(persisted.entries) == 1


def test_get_or_create_source_snapshot_recovers_unique_violation_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = _slack_snapshot()
    db_session = Mock(spec=Session)
    existing_row = Mock(spec=TrustPacketSourceSnapshot)

    lookup_calls = iter([None, existing_row])

    def _get_source_snapshot_by_hash(
        _db_session: Session,
        _source_bundle_hash: str,
    ) -> TrustPacketSourceSnapshot | None:
        return next(lookup_calls)

    monkeypatch.setattr(
        "onyx.db.trust_packet_source_snapshot.get_source_snapshot_by_hash",
        _get_source_snapshot_by_hash,
    )
    monkeypatch.setattr(
        "onyx.db.trust_packet_source_snapshot._insert_source_snapshot",
        lambda _db_session, _snapshot: existing_row,
    )
    monkeypatch.setattr(
        "onyx.db.trust_packet_source_snapshot.is_unique_violation",
        lambda _exc, _constraint: True,
    )
    db_session.flush.side_effect = IntegrityError("stmt", "params", Exception("boom"))

    fetched, was_created = get_or_create_source_snapshot(db_session, snapshot)

    assert fetched is existing_row
    assert was_created is False
    db_session.rollback.assert_called_once()
