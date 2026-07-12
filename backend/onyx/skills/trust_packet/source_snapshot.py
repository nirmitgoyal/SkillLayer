"""Approved source snapshot boundary for trust packets."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any
from typing import Mapping
from typing import Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator

from onyx.skills.trust_packet.schema import ReviewBlocker
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.validator import TrustPacketValidationIssue

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"
SOURCE_METADATA_VALUE_TYPES = str | int | bool | None | list[str]


class SourceSnapshotBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        # Revalidate updates because Pydantic v2 skips validation in model_copy().
        copied = super().model_copy(update=update, deep=deep)
        if update is None:
            return copied
        return self.__class__.model_validate(copied.model_dump(mode="python"))


class SourceDriftReason(StrEnum):
    IDENTITY_CHANGED = "identity_changed"
    CONTENT_CHANGED = "content_changed"
    VERSION_CHANGED = "version_changed"
    ACL_CHANGED = "acl_changed"
    EXCERPT_CHANGED = "excerpt_changed"
    REVOKED_SOURCE = "revoked_source"


class SourceDrift(SourceSnapshotBase):
    source_id: str
    reason: SourceDriftReason
    reviewer_message: str


class ApprovedSourceSnapshotEntry(SourceSnapshotBase):
    source_id: str = Field(min_length=1)
    source_type: SourceType
    tenant_id: str | None = None
    connector_id: int | None = None
    credential_id: int | None = None
    document_id: str = Field(min_length=1)
    chunk_id: int | None = None
    chunk_version: str = Field(min_length=1)
    content_hash: str = Field(pattern=HASH_PATTERN)
    acl_snapshot: tuple[str, ...] = Field(default_factory=tuple)
    allowed_data_points: tuple[str, ...] = Field(min_length=1)
    approved_excerpt: str = Field(min_length=1)
    approved_excerpt_hash: str = Field(pattern=HASH_PATTERN)
    approved_by: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)
    revoked: bool = False
    source_metadata: dict[str, SOURCE_METADATA_VALUE_TYPES] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def _validate_identity(self) -> Self:
        if (self.connector_id is None) != (self.credential_id is None):
            raise ValueError("connector_id and credential_id must be supplied together")
        return self

    @property
    def identity_key(self) -> tuple[str, str, int | None]:
        return (self.source_id, self.document_id, self.chunk_id)

    def canonical_payload(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude_none=True)

    def branch_hash_payload(self) -> dict[str, object]:
        return self.model_dump(
            mode="json",
            exclude={"approved_by", "approved_at", "acl_snapshot", "revoked"},
            exclude_none=True,
        )


class ApprovedSourceSnapshot(SourceSnapshotBase):
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    approved_by: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)
    entries: tuple[ApprovedSourceSnapshotEntry, ...] = Field(min_length=1)
    snapshot_hash: str | None = Field(default=None, pattern=HASH_PATTERN)

    @model_validator(mode="after")
    def _validate_entries_and_hash(self) -> Self:
        source_ids = [entry.source_id for entry in self.entries]
        duplicate_source_ids = sorted(
            source_id
            for source_id in set(source_ids)
            if source_ids.count(source_id) > 1
        )
        if duplicate_source_ids:
            raise ValueError(f"duplicate source ids {duplicate_source_ids}")

        identity_keys = [entry.identity_key for entry in self.entries]
        duplicate_identity_keys = sorted(
            str(identity_key)
            for identity_key in set(identity_keys)
            if identity_keys.count(identity_key) > 1
        )
        if duplicate_identity_keys:
            raise ValueError(f"duplicate source identities {duplicate_identity_keys}")

        computed_hash = self.compute_snapshot_hash()
        if self.snapshot_hash is not None and self.snapshot_hash != computed_hash:
            raise ValueError("snapshot_hash does not match source snapshot contents")

        object.__setattr__(self, "snapshot_hash", computed_hash)
        return self

    @property
    def document_ids(self) -> tuple[str, ...]:
        return tuple(sorted({entry.document_id for entry in self.entries}))

    @property
    def source_ids(self) -> tuple[str, ...]:
        return tuple(sorted({entry.source_id for entry in self.entries}))

    def compute_snapshot_hash(self) -> str:
        payload = {
            "skill_slug": self.skill_slug,
            "entries": [
                entry.branch_hash_payload()
                for entry in sorted(self.entries, key=lambda item: item.identity_key)
            ],
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
        return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def compare_snapshot_entry(
    approved: ApprovedSourceSnapshotEntry,
    current: ApprovedSourceSnapshotEntry,
) -> tuple[SourceDrift, ...]:
    drifts: list[SourceDrift] = []

    approved_identity = (
        approved.source_id,
        approved.source_type,
        approved.tenant_id,
        approved.connector_id,
        approved.credential_id,
        approved.document_id,
        approved.chunk_id,
    )
    current_identity = (
        current.source_id,
        current.source_type,
        current.tenant_id,
        current.connector_id,
        current.credential_id,
        current.document_id,
        current.chunk_id,
    )
    if approved_identity != current_identity:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.IDENTITY_CHANGED,
                reviewer_message="Approved source identity changed.",
            )
        )

    if current.revoked:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.REVOKED_SOURCE,
                reviewer_message="Approved source access was revoked.",
            )
        )
    if approved.content_hash != current.content_hash:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.CONTENT_CHANGED,
                reviewer_message="Approved source content hash changed.",
            )
        )
    if approved.chunk_version != current.chunk_version:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.VERSION_CHANGED,
                reviewer_message="Approved source version changed.",
            )
        )
    if approved.acl_snapshot != current.acl_snapshot:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.ACL_CHANGED,
                reviewer_message="Approved source ACL changed.",
            )
        )
    if approved.approved_excerpt_hash != current.approved_excerpt_hash:
        drifts.append(
            SourceDrift(
                source_id=approved.source_id,
                reason=SourceDriftReason.EXCERPT_CHANGED,
                reviewer_message="Approved source excerpt changed.",
            )
        )

    return tuple(drifts)


def source_boundary_issues_for_claims(
    *,
    claim_ids: tuple[str, ...],
    evidence_claim_ids: tuple[str, ...],
    blockers: tuple[ReviewBlocker, ...],
) -> tuple[TrustPacketValidationIssue, ...]:
    evidence_claim_id_set = set(evidence_claim_ids)
    blocked_claim_ids = {
        claim_id
        for blocker in blockers
        if blocker.code in {"needs_source", "source_conflict"}
        for claim_id in blocker.claim_ids
    }

    issues: list[TrustPacketValidationIssue] = []
    for claim_id in claim_ids:
        if claim_id in evidence_claim_id_set or claim_id in blocked_claim_ids:
            continue
        issues.append(
            TrustPacketValidationIssue(
                code="TP_MISSING_APPROVED_EVIDENCE",
                message=f"claim {claim_id} has no approved evidence or blocker",
            )
        )
    return tuple(issues)
