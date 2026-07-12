"""Canonical Trust Packet v1 schema.

The trust packet is the review contract shared by validation, generated
review docs, GitHub PR content, CI checks, projection DTOs, and UI state.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Literal
from typing import Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator

SCHEMA_VERSION = "trust_packet.v1"


class TrustPacketBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceType(StrEnum):
    NOTION = "notion"
    DOCUMENT = "document"
    SLACK = "slack"
    SUPPORT = "support"
    OTHER = "other"


class ReviewStatus(StrEnum):
    DRAFT = "draft"
    BLOCKED = "blocked"
    VALIDATION_FAILED = "validation_failed"
    STALE = "stale"
    READY = "ready"


class TestStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NEEDS_SOURCE = "needs_source"


class ApprovedSource(TrustPacketBase):
    source_id: str = Field(min_length=1)
    source_type: SourceType
    title: str = Field(min_length=1)
    url_or_document_id: str = Field(min_length=1)
    approved_by: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)
    allowed_scope: str = Field(min_length=1)
    allowed_data_points: list[str] = Field(min_length=1)
    connector_or_import_source: str = Field(min_length=1)


class EvidenceSnippet(TrustPacketBase):
    id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    claim_ids: list[str] = Field(min_length=1)
    retrieval_snippet: str = Field(min_length=1)
    synced_at: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")


class PolicyClaim(TrustPacketBase):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    blocker_ids: list[str] = Field(default_factory=list)


class GeneratedTest(TrustPacketBase):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    expected_behavior: str = Field(min_length=1)
    status: TestStatus
    claim_ids: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class ReviewBlocker(TrustPacketBase):
    id: str = Field(min_length=1)
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    retryable: bool
    claim_ids: list[str] = Field(default_factory=list)


class RuntimeProfile(TrustPacketBase):
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    profile_path: str = Field(min_length=1)
    install_instructions: str = Field(min_length=1)
    test_instructions: str = Field(min_length=1)
    owner: str = Field(min_length=1)


class TrustPacket(TrustPacketBase):
    schema_version: Literal["trust_packet.v1"]
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    generated_at: str = Field(min_length=1)
    source_bundle_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    review_status: ReviewStatus
    approved_sources: list[ApprovedSource] = Field(min_length=1)
    evidence: list[EvidenceSnippet] = Field(min_length=1)
    claims: list[PolicyClaim] = Field(min_length=1)
    tests: list[GeneratedTest] = Field(min_length=1)
    blockers: list[ReviewBlocker]
    runtime_profiles: list[RuntimeProfile] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_relationships(self) -> Self:
        self._validate_unique_values(
            "approved source",
            [source.source_id for source in self.approved_sources],
        )
        self._validate_unique_values(
            "evidence",
            [snippet.id for snippet in self.evidence],
        )
        self._validate_unique_values("claim", [claim.id for claim in self.claims])
        self._validate_unique_values(
            "blocker",
            [blocker.id for blocker in self.blockers],
        )
        self._validate_unique_values(
            "generated test",
            [generated_test.id for generated_test in self.tests],
        )

        approved_source_ids = {source.source_id for source in self.approved_sources}
        evidence_by_id = {snippet.id: snippet for snippet in self.evidence}
        claim_by_id = {claim.id: claim for claim in self.claims}
        evidence_ids = set(evidence_by_id)
        claim_ids = set(claim_by_id)
        blocker_ids = {blocker.id for blocker in self.blockers}

        for snippet in self.evidence:
            if snippet.source_id not in approved_source_ids:
                raise ValueError(
                    f"evidence {snippet.id} references unapproved source {snippet.source_id}"
                )
            unknown_claims = set(snippet.claim_ids) - claim_ids
            if unknown_claims:
                raise ValueError(
                    f"evidence {snippet.id} references unknown claims {sorted(unknown_claims)}"
                )

        for claim in self.claims:
            unknown_evidence = set(claim.evidence_ids) - evidence_ids
            if unknown_evidence:
                raise ValueError(
                    f"claim {claim.id} references unknown evidence {sorted(unknown_evidence)}"
                )
            unknown_blockers = set(claim.blocker_ids) - blocker_ids
            if unknown_blockers:
                raise ValueError(
                    f"claim {claim.id} references unknown blockers {sorted(unknown_blockers)}"
                )
            if not claim.evidence_ids and not claim.blocker_ids:
                raise ValueError(f"claim {claim.id} must have evidence or a blocker")

        for blocker in self.blockers:
            unknown_claims = set(blocker.claim_ids) - claim_ids
            if unknown_claims:
                raise ValueError(
                    f"blocker {blocker.id} references unknown claims {sorted(unknown_claims)}"
                )

        for generated_test in self.tests:
            unknown_claims = set(generated_test.claim_ids) - claim_ids
            if unknown_claims:
                raise ValueError(
                    f"test {generated_test.id} references unknown claims {sorted(unknown_claims)}"
                )
            unknown_evidence = set(generated_test.evidence_ids) - evidence_ids
            if unknown_evidence:
                raise ValueError(
                    f"test {generated_test.id} references unknown evidence {sorted(unknown_evidence)}"
                )

        for snippet in self.evidence:
            for claim_id in snippet.claim_ids:
                claim = claim_by_id[claim_id]
                if snippet.id not in claim.evidence_ids:
                    raise ValueError(
                        f"claim {claim.id} does not list evidence {snippet.id}"
                    )

        for claim in self.claims:
            for evidence_id in claim.evidence_ids:
                snippet = evidence_by_id[evidence_id]
                if claim.id not in snippet.claim_ids:
                    raise ValueError(
                        f"evidence {snippet.id} does not list claim {claim.id}"
                    )

        return self

    @staticmethod
    def _validate_unique_values(namespace: str, values: list[str]) -> None:
        seen: set[str] = set()
        duplicates: list[str] = []
        for value in values:
            if value in seen and value not in duplicates:
                duplicates.append(value)
            seen.add(value)

        if duplicates:
            raise ValueError(f"duplicate {namespace} ids {duplicates}")

    def stable_json(self) -> str:
        return json.dumps(
            self.model_dump(mode="json", exclude_none=True),
            sort_keys=True,
            separators=(",", ":"),
        )
