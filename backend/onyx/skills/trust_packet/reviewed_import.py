"""Server-derived reviewed/import eligibility for trust packets."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import ValidationError

from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.github_install import get_github_install
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringGenerationPayload,
)
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.pilot_outcome import PilotBlockerState
from onyx.skills.trust_packet.pilot_outcome import PilotGithubMergeState
from onyx.skills.trust_packet.pilot_outcome import PilotOutcomeEvidence
from onyx.skills.trust_packet.pilot_outcome import PilotReviewerDecision
from onyx.skills.trust_packet.pilot_outcome import PilotRuntimeTestStatus
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.validator import validate_trust_packet_folder

_GIT_SHA_PATTERN = r"^[a-f0-9]{40}$"
_HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"
_SEND_DISCOUNT_OFFER = "send_discount_offer"
_WHATSAPP = "whatsapp"
_ALLOWED_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.CREATED,
        GitHubPublishState.UPDATED,
    }
)


class ReviewedImportCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str = Field(pattern=_HASH_PATTERN)
    run_id: UUID


class ReviewedImportGitHubEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    target: GitHubRepoTarget
    pr_url: str
    head_sha: str = Field(pattern=_GIT_SHA_PATTERN)
    validated_head_sha: str = Field(pattern=_GIT_SHA_PATTERN)
    check_status: ProjectionCheckStatus
    reviewer_email: str = Field(min_length=3)
    reviewer_decision: PilotReviewerDecision
    github_merge_state: PilotGithubMergeState
    runtime_owner_hint: str | None = None


class ReviewedImportGitHubVerifier(Protocol):
    def verify_reviewed_import(
        self,
        *,
        candidate: ReviewedImportCandidate,
        projection_pr_url: str,
        expected_target: GitHubRepoTarget,
    ) -> ReviewedImportGitHubEvidence: ...


class ReviewedImportGenerationRun(Protocol):
    @property
    def id(self) -> UUID: ...

    @property
    def skill_slug(self) -> str: ...

    @property
    def source_bundle_hash(self) -> str: ...

    @property
    def status(self) -> object: ...

    @property
    def request_payload(self) -> object: ...

    @property
    def artifact_root(self) -> object: ...


class ReviewedImportProjectionRow(Protocol):
    @property
    def generation_run_id(self) -> UUID | None: ...

    @property
    def skill_slug(self) -> str: ...

    @property
    def source_bundle_hash(self) -> str: ...

    @property
    def github_target_owner(self) -> str: ...

    @property
    def github_target_repo(self) -> str: ...

    @property
    def pr_url(self) -> str | None: ...

    @property
    def pr_head_sha(self) -> str | None: ...

    @property
    def validated_head_sha(self) -> str | None: ...

    @property
    def publish_state(self) -> object: ...


def build_reviewed_import_outcome_from_server_evidence(
    *,
    candidate: ReviewedImportCandidate,
    source_snapshot: ApprovedSourceSnapshot | None,
    generation_run: ReviewedImportGenerationRun | None,
    projection_row: ReviewedImportProjectionRow | None,
    github_evidence: ReviewedImportGitHubEvidence,
) -> PilotOutcomeEvidence:
    if source_snapshot is None or generation_run is None or projection_row is None:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    _require_phase_6_skill(candidate)
    _require_source_snapshot(candidate, source_snapshot)

    with get_session_with_current_tenant() as db_session:
        install = get_github_install(db_session)
    if install is None:
        # No GitHub App install configured for this tenant — import blocked.
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    expected_target = GitHubRepoTarget(
        owner=install.target_owner, repo=install.target_repo
    )

    payload = _payload_from_generation_run(candidate, generation_run)
    packet = _validated_packet_from_generation_run(candidate, generation_run, payload)
    _require_projection(candidate, projection_row, expected_target)
    _require_github_evidence(projection_row, github_evidence, expected_target)
    _require_runtime_metadata(packet, payload, github_evidence)

    return PilotOutcomeEvidence(
        skill_slug=candidate.skill_slug,
        source_bundle_hash=candidate.source_bundle_hash,
        pr_url=github_evidence.pr_url,
        pr_head_sha=github_evidence.head_sha,
        validated_head_sha=github_evidence.validated_head_sha,
        check_status=github_evidence.check_status,
        reviewer_email=github_evidence.reviewer_email,
        reviewer_decision=github_evidence.reviewer_decision,
        github_merge_state=github_evidence.github_merge_state,
        blocker_state=PilotBlockerState.NONE,
        runtime_profile=payload.runtime_profile,
        runtime_test_status=PilotRuntimeTestStatus.PASSED,
        runtime_test_owner=payload.roles.runtime_owner,
        runtime_test_notes=(
            "Server verified source evidence, generation artifacts, safe PR "
            "target, exact-head check, GitHub review state, blocker state, "
            "runtime profile, and runtime owner before reviewed import."
        ),
    )


def _require_phase_6_skill(candidate: ReviewedImportCandidate) -> None:
    if candidate.skill_slug != _SEND_DISCOUNT_OFFER:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")


def _require_source_snapshot(
    candidate: ReviewedImportCandidate,
    source_snapshot: ApprovedSourceSnapshot,
) -> None:
    if source_snapshot.skill_slug != candidate.skill_slug:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if source_snapshot.snapshot_hash != candidate.source_bundle_hash:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if any(entry.revoked for entry in source_snapshot.entries):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")


def _payload_from_generation_run(
    candidate: ReviewedImportCandidate,
    generation_run: ReviewedImportGenerationRun,
) -> TrustPacketAuthoringGenerationPayload:
    if getattr(generation_run, "id", None) != candidate.run_id:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if getattr(generation_run, "skill_slug", None) != candidate.skill_slug:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if (
        getattr(generation_run, "source_bundle_hash", None)
        != candidate.source_bundle_hash
    ):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if _generation_status(generation_run) != TrustPacketGenerationStatus.SUCCEEDED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    payload = _payload_from_request_payload(
        getattr(generation_run, "request_payload", None)
    )
    if payload.skill_slug != candidate.skill_slug:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if payload.source_bundle_hash != candidate.source_bundle_hash:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if payload.runtime_profile != _WHATSAPP:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    return payload


def _validated_packet_from_generation_run(
    candidate: ReviewedImportCandidate,
    generation_run: ReviewedImportGenerationRun,
    payload: TrustPacketAuthoringGenerationPayload,
) -> TrustPacket:
    artifact_root_value = getattr(generation_run, "artifact_root", None)
    if not isinstance(artifact_root_value, str):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    artifact_root = Path(artifact_root_value)
    if artifact_root != payload.artifact_root_path:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    validation = validate_trust_packet_folder(artifact_root)
    if not validation.is_valid:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    packet = _packet_from_artifact_root(artifact_root)
    if packet.skill_slug != candidate.skill_slug:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if packet.source_bundle_hash != candidate.source_bundle_hash:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if packet.blockers:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    return packet


def _require_projection(
    candidate: ReviewedImportCandidate,
    projection_row: ReviewedImportProjectionRow,
    expected_target: GitHubRepoTarget,
) -> None:
    if getattr(projection_row, "generation_run_id", None) != candidate.run_id:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if getattr(projection_row, "skill_slug", None) != candidate.skill_slug:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if (
        getattr(projection_row, "source_bundle_hash", None)
        != candidate.source_bundle_hash
    ):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if _publish_state(projection_row) not in _ALLOWED_PUBLISH_STATES:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    target_owner = getattr(projection_row, "github_target_owner", None)
    target_repo = getattr(projection_row, "github_target_repo", None)
    if not isinstance(target_owner, str) or not isinstance(target_repo, str):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    try:
        target = GitHubRepoTarget(owner=target_owner, repo=target_repo)
    except ValidationError:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None
    if target != expected_target:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    pr_url = getattr(projection_row, "pr_url", None)
    if not isinstance(pr_url, str) or not is_safe_github_pr_url(pr_url, target):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")


def _require_github_evidence(
    projection_row: ReviewedImportProjectionRow,
    github_evidence: ReviewedImportGitHubEvidence,
    expected_target: GitHubRepoTarget,
) -> None:
    if github_evidence.target != expected_target:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.pr_url != getattr(projection_row, "pr_url", None):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.head_sha != getattr(projection_row, "pr_head_sha", None):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.validated_head_sha != getattr(
        projection_row, "validated_head_sha", None
    ):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.head_sha != github_evidence.validated_head_sha:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.check_status != ProjectionCheckStatus.PASSED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.reviewer_decision != PilotReviewerDecision.MERGED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if github_evidence.github_merge_state != PilotGithubMergeState.MERGED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")


def _require_runtime_metadata(
    packet: TrustPacket,
    payload: TrustPacketAuthoringGenerationPayload,
    github_evidence: ReviewedImportGitHubEvidence,
) -> None:
    if len(packet.runtime_profiles) != 1:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")

    runtime_profile = packet.runtime_profiles[0]
    if runtime_profile.runtime != _WHATSAPP:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if runtime_profile.runtime != payload.runtime_profile:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if runtime_profile.owner != payload.roles.runtime_owner:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if (
        github_evidence.runtime_owner_hint is not None
        and github_evidence.runtime_owner_hint != payload.roles.runtime_owner
    ):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")


def _generation_status(
    generation_run: ReviewedImportGenerationRun,
) -> TrustPacketGenerationStatus:
    try:
        return TrustPacketGenerationStatus(getattr(generation_run, "status", None))
    except (TypeError, ValueError):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None


def _payload_from_request_payload(
    request_payload: object,
) -> TrustPacketAuthoringGenerationPayload:
    try:
        return TrustPacketAuthoringGenerationPayload.model_validate(request_payload)
    except ValidationError:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None


def _packet_from_artifact_root(artifact_root: Path) -> TrustPacket:
    try:
        return TrustPacket.model_validate_json(
            (artifact_root / "trust_packet.json").read_text(encoding="utf-8")
        )
    except (OSError, ValidationError, ValueError):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None


def _publish_state(projection_row: ReviewedImportProjectionRow) -> GitHubPublishState:
    try:
        return GitHubPublishState(getattr(projection_row, "publish_state", None))
    except (TypeError, ValueError):
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None
