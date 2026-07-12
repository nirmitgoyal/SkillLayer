from __future__ import annotations

from datetime import datetime
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketSourceSnapshot
from onyx.db.models import TrustPacketSourceSnapshotEntry
from onyx.db.utils import is_unique_violation
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry


def _parse_utc_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_utc_datetime(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _snapshot_query():
    return select(TrustPacketSourceSnapshot).options(
        selectinload(TrustPacketSourceSnapshot.entries)
    )


def source_snapshot_from_row(
    row: TrustPacketSourceSnapshot,
) -> ApprovedSourceSnapshot:
    entries = tuple(
        ApprovedSourceSnapshotEntry(
            source_id=entry.source_id,
            source_type=SourceType(entry.source_type),
            tenant_id=entry.tenant_id,
            connector_id=entry.connector_id,
            credential_id=entry.credential_id,
            document_id=entry.document_id,
            chunk_id=entry.chunk_id,
            chunk_version=entry.chunk_version,
            content_hash=entry.content_hash,
            acl_snapshot=tuple(entry.acl_snapshot),
            allowed_data_points=tuple(entry.allowed_data_points),
            approved_excerpt=entry.approved_excerpt,
            approved_excerpt_hash=entry.approved_excerpt_hash,
            approved_by=entry.approved_by,
            approved_at=_format_utc_datetime(entry.approved_at),
            revoked=entry.revoked_at is not None,
            source_metadata=dict(entry.source_metadata),
        )
        for entry in sorted(
            row.entries,
            key=lambda item: (item.source_id, item.document_id, item.chunk_id or -1),
        )
    )
    return ApprovedSourceSnapshot(
        skill_slug=row.skill_slug,
        approved_by=row.approved_by,
        approved_at=_format_utc_datetime(row.approved_at),
        entries=entries,
        snapshot_hash=row.source_bundle_hash,
    )


def _insert_source_snapshot(
    db_session: Session,
    snapshot: ApprovedSourceSnapshot,
) -> TrustPacketSourceSnapshot:
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("Approved source snapshot must include a snapshot_hash")

    row = TrustPacketSourceSnapshot(
        skill_slug=snapshot.skill_slug,
        source_bundle_hash=snapshot_hash,
        approved_by=snapshot.approved_by,
        approved_at=_parse_utc_datetime(snapshot.approved_at),
    )
    for entry in snapshot.entries:
        row.entries.append(
            TrustPacketSourceSnapshotEntry(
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
        )

    db_session.add(row)
    return row


def create_source_snapshot(
    db_session: Session,
    snapshot: ApprovedSourceSnapshot,
) -> TrustPacketSourceSnapshot:
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("Approved source snapshot must include a snapshot_hash")

    _insert_source_snapshot(db_session, snapshot)
    db_session.commit()
    created = get_source_snapshot_by_hash(db_session, snapshot_hash)
    if created is None:
        raise ValueError(
            f"Source snapshot with hash {snapshot_hash} was not found after commit"
        )

    return created


def get_source_snapshot_by_hash(
    db_session: Session,
    source_bundle_hash: str,
) -> TrustPacketSourceSnapshot | None:
    stmt = _snapshot_query().where(
        TrustPacketSourceSnapshot.source_bundle_hash == source_bundle_hash
    )
    return db_session.scalar(stmt)


def get_approved_source_snapshot_by_hash(
    db_session: Session,
    *,
    skill_slug: str,
    source_bundle_hash: str,
) -> ApprovedSourceSnapshot | None:
    stmt = _snapshot_query().where(
        TrustPacketSourceSnapshot.skill_slug == skill_slug,
        TrustPacketSourceSnapshot.source_bundle_hash == source_bundle_hash,
    )
    row = db_session.scalar(stmt)
    if row is None:
        return None
    return source_snapshot_from_row(row)


def get_or_create_source_snapshot(
    db_session: Session,
    snapshot: ApprovedSourceSnapshot,
) -> tuple[TrustPacketSourceSnapshot, bool]:
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("Approved source snapshot must include a snapshot_hash")

    existing = get_source_snapshot_by_hash(db_session, snapshot_hash)
    if existing is not None:
        return existing, False

    _insert_source_snapshot(db_session, snapshot)
    try:
        db_session.flush()
        db_session.commit()
    except IntegrityError as exc:
        db_session.rollback()
        if not is_unique_violation(exc, "uq_trust_packet_source_snapshot_skill_hash"):
            raise
        existing_after_race = get_source_snapshot_by_hash(db_session, snapshot_hash)
        if existing_after_race is not None:
            return existing_after_race, False
        raise

    created = get_source_snapshot_by_hash(db_session, snapshot_hash)
    if created is None:
        raise ValueError(
            f"Source snapshot with hash {snapshot_hash} was not found after commit"
        )
    return created, True


def get_source_snapshot_document_ids(
    db_session: Session,
    source_bundle_hash: str,
) -> tuple[str, ...]:
    stmt = (
        select(TrustPacketSourceSnapshotEntry.document_id)
        .join(TrustPacketSourceSnapshot)
        .where(TrustPacketSourceSnapshot.source_bundle_hash == source_bundle_hash)
        .order_by(TrustPacketSourceSnapshotEntry.document_id.asc())
    )
    return tuple(db_session.scalars(stmt).all())
