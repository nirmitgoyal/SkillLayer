"""Reviewer-safe trust-packet projection DTOs and ready guard."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from uuid import UUID

import yaml
from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.reviewer_surface import build_reviewer_surface
from onyx.skills.trust_packet.reviewer_surface import EgressSummaryView
from onyx.skills.trust_packet.reviewer_surface import ReviewerSurface
from onyx.skills.trust_packet.reviewer_surface import ScanVerdictView
from onyx.skills.trust_packet.reviewer_surface import ScriptArtifactView
from onyx.skills.trust_packet.schema import ReviewBlocker
from onyx.skills.trust_packet.schema import TestStatus
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.status import compute_readiness_status
from onyx.skills.trust_packet.status import ReadinessSignals
from onyx.skills.trust_packet.status import ReadinessStatus
from onyx.skills.trust_packet.validator import TrustPacketValidationResult
from onyx.skills.trust_packet.validator import validate_trust_packet_folder


class ProjectionCheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    PENDING = "pending"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class ProjectionFreshnessStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    GITHUB_UNAVAILABLE = "github_unavailable"


class ProjectionKind(StrEnum):
    ARTIFACT = "artifact"
    LIFECYCLE = "lifecycle"


class DirectoryEntryKind(StrEnum):
    DIRECTORY = "directory"
    FILE = "file"


RUNTIME_LOCK_COPY = (
    "Runtime import/use remains locked until reviewed/import verification passes."
)
RUNTIME_ELIGIBLE_COPY = (
    "Reviewed/import verification passed. Runtime import is eligible, but this "
    "read-only projection still does not install, activate, sandbox-push, or "
    "execute the skill."
)
_RUNTIME_DISPLAY_NAMES = {
    "elevenlabs": "ElevenLabs",
    "whatsapp": "WhatsApp",
}
_GITHUB_DEFAULT_BRANCH = "main"
_SKILL_FRONTMATTER_REGEX = re.compile(
    r"\A---[ \t]*\r?\n(?P<frontmatter>.*?)(?:\r?\n)---[ \t]*(?:\r?\n|\Z)",
    re.DOTALL,
)
_IGNORED_DIRECTORY_ENTRY_PARTS = frozenset({"__pycache__"})
_IGNORED_DIRECTORY_ENTRY_SUFFIXES = (".pyc", ".pyo")


class _ProjectionBase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TrustPacketProjectionInput(_ProjectionBase):
    artifact_root: Path
    target: GitHubRepoTarget
    pr_url: str | None = None
    pr_head_sha: str | None = None
    validated_head_sha: str | None = None
    check_status: ProjectionCheckStatus
    publish_state: GitHubPublishState
    generation_status: TrustPacketGenerationStatus | None = None
    generation_run_id: UUID | None = None
    last_refreshed_at: AwareDatetime
    now: AwareDatetime
    cache_ttl_seconds: int = Field(gt=0)
    github_unavailable: bool = False


class TrustPacketLifecycleProjectionInput(_ProjectionBase):
    skill_slug: str
    source_bundle_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    generation_run_id: UUID
    generation_status: TrustPacketGenerationStatus
    terminal_error_code: str | None = None
    terminal_error_message: str | None = None
    last_refreshed_at: AwareDatetime
    now: AwareDatetime
    cache_ttl_seconds: int = Field(gt=0)


class TrustPacketProjectionFreshness(_ProjectionBase):
    status: ProjectionFreshnessStatus
    last_refreshed_at: datetime
    stale_after: datetime
    etag: str


class TrustPacketProjectionPrState(_ProjectionBase):
    url: str | None
    is_safe_url: bool
    skill_directory_url: str
    head_sha: str | None
    validated_head_sha: str | None
    publish_state: GitHubPublishState
    check_status: ProjectionCheckStatus


class ClaimEvidenceTestProjectionRow(_ProjectionBase):
    claim_id: str
    claim_text: str
    evidence_count: int
    test_count: int
    blocker_count: int
    status: ReadinessStatus
    blocker_messages: tuple[str, ...]


class TrustPacketDirectoryEntry(_ProjectionBase):
    path: str
    entry_type: DirectoryEntryKind


class TrustPacketProjection(_ProjectionBase):
    projection_kind: ProjectionKind = ProjectionKind.ARTIFACT
    skill_slug: str
    skill_description: str | None = None
    directory_entries: tuple[TrustPacketDirectoryEntry, ...] = ()
    source_bundle_hash: str
    run_id: UUID | None = None
    readiness: ReadinessStatus
    is_ready: bool
    ui_copy: str
    ready_blockers: tuple[str, ...]
    runtime_locked: bool = True
    runtime_import_eligible: bool = False
    runtime_gate_id: UUID | None = None
    runtime_lock_copy: str = RUNTIME_LOCK_COPY
    pr: TrustPacketProjectionPrState
    freshness: TrustPacketProjectionFreshness
    approved_source_count: int
    claim_count: int
    test_count: int
    blocker_count: int
    runtime_profiles: tuple[str, ...]
    claim_evidence_test_rows: tuple[ClaimEvidenceTestProjectionRow, ...]
    script_artifacts: tuple[ScriptArtifactView, ...] = ()
    capability_manifest: Mapping[str, object] | None = None
    scan_verdict: ScanVerdictView | None = None
    egress_summary: EgressSummaryView | None = None


class TrustPacketSkillIndexItem(_ProjectionBase):
    skill_slug: str
    source_bundle_hash: str | None = None
    run_id: UUID | None = None
    readiness: ReadinessStatus
    pr_url: str | None
    publish_state: GitHubPublishState | None = None
    last_refreshed_at: datetime
    stale_after: datetime
    blocker_count: int
    ui_copy: str


class TrustPacketSkillIndexResponse(_ProjectionBase):
    skills: tuple[TrustPacketSkillIndexItem, ...]


class TrustPacketLifecycleProjection(_ProjectionBase):
    projection_kind: ProjectionKind = ProjectionKind.LIFECYCLE
    skill_slug: str
    source_bundle_hash: str
    run_id: UUID
    readiness: ReadinessStatus
    is_ready: bool
    ui_copy: str
    ready_blockers: tuple[str, ...]
    pr_url: str | None = None
    generation_status: TrustPacketGenerationStatus
    runtime_locked: bool = True
    runtime_import_eligible: bool = False
    runtime_gate_id: UUID | None = None
    runtime_lock_copy: str = RUNTIME_LOCK_COPY
    last_refreshed_at: datetime
    stale_after: datetime


_SUCCESS_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.CREATED,
        GitHubPublishState.UPDATED,
    }
)
_PERMISSION_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.PERMISSION_DENIED,
        GitHubPublishState.APP_UNINSTALLED,
    }
)
_STALE_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.STALE_HEAD,
        GitHubPublishState.CHECK_STALE,
    }
)
_SOURCE_CONFLICT_CODES = frozenset({"source_conflict", "tp_source_conflict"})


@dataclass(frozen=True, slots=True)
class _ProjectionArtifacts:
    packet: TrustPacket
    validation: TrustPacketValidationResult


@dataclass(frozen=True, slots=True)
class _ProjectionFreshnessState:
    status: ProjectionFreshnessStatus
    stale_after: datetime


@dataclass(frozen=True, slots=True)
class _ProjectionReadinessState:
    status: ReadinessStatus
    is_ready: bool
    ui_copy: str
    ready_blockers: tuple[str, ...]


def build_trust_packet_projection(
    projection_input: TrustPacketProjectionInput,
) -> TrustPacketProjection:
    artifacts = _load_projection_artifacts(projection_input)
    skill_description = _read_skill_description(projection_input.artifact_root)
    directory_entries = _directory_entries(projection_input.artifact_root)
    rows = _claim_evidence_test_rows(artifacts.packet)
    reviewer_surface = build_reviewer_surface(projection_input.artifact_root)
    pr = _build_pr_state(
        projection_input,
        skill_slug=artifacts.packet.skill_slug,
    )
    freshness_state = _projection_freshness_state(projection_input)
    readiness_state = _compute_projection_readiness(
        packet=artifacts.packet,
        projection_input=projection_input,
        validation=artifacts.validation,
        pr=pr,
        freshness_status=freshness_state.status,
        rows=rows,
        scan_verdict=reviewer_surface.scan_verdict if reviewer_surface else None,
    )
    freshness = _build_projection_freshness(
        packet=artifacts.packet,
        skill_description=skill_description,
        directory_entries=directory_entries,
        projection_input=projection_input,
        readiness_state=readiness_state,
        pr=pr,
        freshness_state=freshness_state,
        rows=rows,
        reviewer_surface=reviewer_surface,
    )

    return TrustPacketProjection(
        projection_kind=ProjectionKind.ARTIFACT,
        skill_slug=artifacts.packet.skill_slug,
        skill_description=skill_description,
        directory_entries=directory_entries,
        source_bundle_hash=artifacts.packet.source_bundle_hash,
        run_id=projection_input.generation_run_id,
        readiness=readiness_state.status,
        is_ready=readiness_state.is_ready,
        ui_copy=readiness_state.ui_copy,
        ready_blockers=readiness_state.ready_blockers,
        runtime_locked=True,
        runtime_import_eligible=False,
        runtime_gate_id=None,
        runtime_lock_copy=_runtime_lock_copy(
            tuple(profile.runtime for profile in artifacts.packet.runtime_profiles)
        ),
        pr=pr,
        freshness=freshness,
        approved_source_count=len(artifacts.packet.approved_sources),
        claim_count=len(artifacts.packet.claims),
        test_count=len(artifacts.packet.tests),
        blocker_count=len(readiness_state.ready_blockers),
        runtime_profiles=tuple(
            profile.runtime for profile in artifacts.packet.runtime_profiles
        ),
        claim_evidence_test_rows=rows,
        script_artifacts=(
            reviewer_surface.script_artifacts if reviewer_surface else ()
        ),
        capability_manifest=(
            reviewer_surface.capability_manifest if reviewer_surface else None
        ),
        scan_verdict=reviewer_surface.scan_verdict if reviewer_surface else None,
        egress_summary=reviewer_surface.egress_summary if reviewer_surface else None,
    )


def projection_to_index_item(
    projection: TrustPacketProjection,
) -> TrustPacketSkillIndexItem:
    return TrustPacketSkillIndexItem(
        skill_slug=projection.skill_slug,
        source_bundle_hash=projection.source_bundle_hash,
        run_id=projection.run_id,
        readiness=projection.readiness,
        pr_url=projection.pr.url,
        publish_state=projection.pr.publish_state,
        last_refreshed_at=projection.freshness.last_refreshed_at,
        stale_after=projection.freshness.stale_after,
        blocker_count=projection.blocker_count,
        ui_copy=projection.ui_copy,
    )


def projection_with_reviewed_import_gate(
    projection: TrustPacketProjection,
    *,
    runtime_gate_id: UUID,
) -> TrustPacketProjection:
    eligible_projection = projection.model_copy(
        update={
            "runtime_locked": False,
            "runtime_import_eligible": True,
            "runtime_gate_id": runtime_gate_id,
            "runtime_lock_copy": RUNTIME_ELIGIBLE_COPY,
        }
    )
    return eligible_projection.model_copy(
        update={
            "freshness": eligible_projection.freshness.model_copy(
                update={
                    "etag": _projection_etag(
                        {
                            "base_etag": projection.freshness.etag,
                            "runtime_locked": eligible_projection.runtime_locked,
                            "runtime_import_eligible": (
                                eligible_projection.runtime_import_eligible
                            ),
                            "runtime_gate_id": str(eligible_projection.runtime_gate_id),
                            "runtime_lock_copy": eligible_projection.runtime_lock_copy,
                        }
                    )
                }
            )
        }
    )


def _runtime_lock_copy(runtime_profiles: Sequence[str]) -> str:
    runtime_names = tuple(
        dict.fromkeys(
            _runtime_display_name(runtime_profile)
            for runtime_profile in runtime_profiles
            if runtime_profile.strip()
        )
    )
    if len(runtime_names) != 1:
        return RUNTIME_LOCK_COPY
    return (
        f"{runtime_names[0]} import/use remains locked until reviewed/import "
        "verification passes."
    )


def _runtime_display_name(runtime_profile: str) -> str:
    normalized = runtime_profile.removesuffix(".md").strip().lower()
    return _RUNTIME_DISPLAY_NAMES.get(normalized, runtime_profile.strip())


def _read_skill_description(artifact_root: Path) -> str | None:
    skill_path = artifact_root / "SKILL.md"
    try:
        content = skill_path.read_text(encoding="utf-8")
    except OSError:
        return None

    match = _SKILL_FRONTMATTER_REGEX.match(content)
    if match is None:
        return None

    try:
        frontmatter = yaml.safe_load(match.group("frontmatter")) or {}
    except yaml.YAMLError:
        return None

    if not isinstance(frontmatter, Mapping):
        return None

    description = frontmatter.get("description")
    if not isinstance(description, str):
        return None

    normalized_description = " ".join(description.split())
    return normalized_description or None


def _directory_entries(artifact_root: Path) -> tuple[TrustPacketDirectoryEntry, ...]:
    entries: list[TrustPacketDirectoryEntry] = []
    for path in sorted(artifact_root.rglob("*")):
        try:
            relative_path = path.relative_to(artifact_root)
        except ValueError:
            continue

        relative_parts = relative_path.parts
        if (
            not relative_parts
            or any(part in _IGNORED_DIRECTORY_ENTRY_PARTS for part in relative_parts)
            or relative_path.suffix in _IGNORED_DIRECTORY_ENTRY_SUFFIXES
        ):
            continue

        if path.is_dir():
            entry_type = DirectoryEntryKind.DIRECTORY
        elif path.is_file():
            entry_type = DirectoryEntryKind.FILE
        else:
            continue

        entries.append(
            TrustPacketDirectoryEntry(
                path=relative_path.as_posix(),
                entry_type=entry_type,
            )
        )
    return tuple(entries)


def build_lifecycle_projection(
    projection_input: TrustPacketLifecycleProjectionInput,
) -> TrustPacketLifecycleProjection:
    stale_after = projection_input.last_refreshed_at + timedelta(
        seconds=projection_input.cache_ttl_seconds
    )
    if projection_input.generation_status in {
        TrustPacketGenerationStatus.QUEUED,
        TrustPacketGenerationStatus.RUNNING,
        TrustPacketGenerationStatus.CANCEL_REQUESTED,
    }:
        readiness = ReadinessStatus.GENERATION_IN_PROGRESS
        if projection_input.generation_status == TrustPacketGenerationStatus.QUEUED:
            ui_copy = "Draft generation is queued"
        else:
            ui_copy = "Draft generation is running"
        blockers = (ui_copy,)
    elif projection_input.generation_status in {
        TrustPacketGenerationStatus.FAILED,
        TrustPacketGenerationStatus.DEADLINE_EXCEEDED,
    }:
        readiness = ReadinessStatus.VALIDATION_FAILED
        ui_copy = projection_input.terminal_error_message or "Draft generation failed"
        blockers = (ui_copy,)
    elif projection_input.generation_status == TrustPacketGenerationStatus.CANCELLED:
        readiness = ReadinessStatus.BLOCKED
        ui_copy = "Draft generation was cancelled"
        blockers = (ui_copy,)
    else:
        readiness = ReadinessStatus.DRAFT
        ui_copy = "Draft artifacts are not projected yet"
        blockers = (ui_copy,)
    return TrustPacketLifecycleProjection(
        skill_slug=projection_input.skill_slug,
        source_bundle_hash=projection_input.source_bundle_hash,
        run_id=projection_input.generation_run_id,
        readiness=readiness,
        is_ready=False,
        ui_copy=ui_copy,
        ready_blockers=blockers,
        generation_status=projection_input.generation_status,
        last_refreshed_at=projection_input.last_refreshed_at,
        stale_after=stale_after,
    )


def _load_projection_artifacts(
    projection_input: TrustPacketProjectionInput,
) -> _ProjectionArtifacts:
    packet = TrustPacket.model_validate_json(
        (projection_input.artifact_root / "trust_packet.json").read_text(
            encoding="utf-8"
        )
    )
    validation = validate_trust_packet_folder(projection_input.artifact_root)
    return _ProjectionArtifacts(packet=packet, validation=validation)


def _build_pr_state(
    projection_input: TrustPacketProjectionInput,
    *,
    skill_slug: str,
) -> TrustPacketProjectionPrState:
    safe_pr_url = is_safe_github_pr_url(
        projection_input.pr_url,
        projection_input.target,
    )
    return TrustPacketProjectionPrState(
        url=projection_input.pr_url if safe_pr_url else None,
        is_safe_url=safe_pr_url,
        skill_directory_url=_github_skill_directory_url(
            projection_input.target,
            skill_slug,
        ),
        head_sha=projection_input.pr_head_sha,
        validated_head_sha=projection_input.validated_head_sha,
        publish_state=projection_input.publish_state,
        check_status=projection_input.check_status,
    )


def _github_skill_directory_url(
    target: GitHubRepoTarget,
    skill_slug: str,
) -> str:
    return (
        f"https://github.com/{target.owner}/{target.repo}/tree/"
        f"{_GITHUB_DEFAULT_BRANCH}/{skill_slug}"
    )


def _projection_freshness_state(
    projection_input: TrustPacketProjectionInput,
) -> _ProjectionFreshnessState:
    stale_after = _stale_after(projection_input)
    return _ProjectionFreshnessState(
        status=_freshness_status(projection_input, stale_after),
        stale_after=stale_after,
    )


def _compute_projection_readiness(
    *,
    packet: TrustPacket,
    projection_input: TrustPacketProjectionInput,
    validation: TrustPacketValidationResult,
    pr: TrustPacketProjectionPrState,
    freshness_status: ProjectionFreshnessStatus,
    rows: tuple[ClaimEvidenceTestProjectionRow, ...],
    scan_verdict: ScanVerdictView | None = None,
) -> _ProjectionReadinessState:
    exact_head_passed = _exact_head_passed(projection_input)
    ready_blockers = _ready_blockers(
        packet=packet,
        projection_input=projection_input,
        validation_is_valid=validation.is_valid,
        validation_message=_validation_message(validation),
        safe_pr_url=pr.is_safe_url,
        freshness_status=freshness_status,
        exact_head_passed=exact_head_passed,
        rows=rows,
        scan_verdict=scan_verdict,
    )
    readiness = compute_readiness_status(
        ReadinessSignals(
            has_permission_denied=_has_permission_denied(projection_input),
            has_validation_failed=(
                not validation.is_valid
                or projection_input.check_status == ProjectionCheckStatus.FAILED
                or _has_failed_tests(packet)
                or _has_missing_test_coverage(rows)
                or projection_input.generation_status
                in {
                    TrustPacketGenerationStatus.FAILED,
                    TrustPacketGenerationStatus.DEADLINE_EXCEEDED,
                }
            ),
            has_missing_evidence=_has_missing_evidence(packet, rows),
            has_source_conflict=_has_source_conflict(packet),
            has_blocker=(
                bool(packet.blockers)
                or not pr.is_safe_url
                or _has_blocking_publish_state_for_readiness(
                    projection_input,
                    exact_head_passed=exact_head_passed,
                )
                or projection_input.generation_status
                == TrustPacketGenerationStatus.CANCELLED
                or (scan_verdict is not None and scan_verdict.is_flagged)
            ),
            is_stale=(
                # ponytail: cache-age past the refresh TTL is a re-poll hint,
                # not a readiness signal. The `/skills` list never refreshes the
                # cache, so age alone must not flip a GitHub-confirmed-green
                # skill to STALE. Only real staleness gates readiness:
                # github-unavailable, a future (corrupt-clock) timestamp,
                # head-mismatch, or a stale check/publish state.
                freshness_status == ProjectionFreshnessStatus.GITHUB_UNAVAILABLE
                or _has_future_refresh_timestamp(projection_input)
                or _has_exact_head_mismatch(projection_input)
                or projection_input.check_status == ProjectionCheckStatus.STALE
                or _has_stale_publish_state(projection_input)
            ),
            ci_pending=projection_input.check_status == ProjectionCheckStatus.PENDING,
            generation_in_progress=_generation_in_progress(
                projection_input.generation_status
            ),
            has_safe_pr_url=pr.is_safe_url,
            github_check_passed=(
                exact_head_passed
                and projection_input.generation_status
                == TrustPacketGenerationStatus.SUCCEEDED
            ),
        )
    )
    return _ProjectionReadinessState(
        status=readiness,
        is_ready=readiness == ReadinessStatus.READY,
        ui_copy=_readiness_message(readiness, ready_blockers),
        ready_blockers=ready_blockers,
    )


def _build_projection_freshness(
    *,
    packet: TrustPacket,
    skill_description: str | None,
    directory_entries: tuple[TrustPacketDirectoryEntry, ...],
    projection_input: TrustPacketProjectionInput,
    readiness_state: _ProjectionReadinessState,
    pr: TrustPacketProjectionPrState,
    freshness_state: _ProjectionFreshnessState,
    rows: tuple[ClaimEvidenceTestProjectionRow, ...],
    reviewer_surface: ReviewerSurface | None,
) -> TrustPacketProjectionFreshness:
    last_refreshed_at = _effective_last_refreshed_at(projection_input)
    scan_verdict = reviewer_surface.scan_verdict if reviewer_surface else None
    egress_summary = reviewer_surface.egress_summary if reviewer_surface else None
    script_artifacts = reviewer_surface.script_artifacts if reviewer_surface else ()
    capability_manifest = (
        reviewer_surface.capability_manifest if reviewer_surface else None
    )
    etag = _projection_etag(
        {
            "skill_slug": packet.skill_slug,
            "skill_description": skill_description,
            "directory_entries": directory_entries,
            "source_bundle_hash": packet.source_bundle_hash,
            "readiness": readiness_state.status,
            "ui_copy": readiness_state.ui_copy,
            "ready_blockers": readiness_state.ready_blockers,
            "pr": pr,
            "freshness_status": freshness_state.status,
            "last_refreshed_at": last_refreshed_at,
            "stale_after": freshness_state.stale_after,
            "approved_source_count": len(packet.approved_sources),
            "claim_count": len(packet.claims),
            "test_count": len(packet.tests),
            "blocker_count": len(readiness_state.ready_blockers),
            "runtime_profiles": tuple(
                profile.runtime for profile in packet.runtime_profiles
            ),
            "claim_evidence_test_rows": rows,
            "scan_verdict": dataclasses.asdict(scan_verdict) if scan_verdict else None,
            "egress_summary": (
                dataclasses.asdict(egress_summary) if egress_summary else None
            ),
            "script_artifacts": [
                dataclasses.asdict(script) for script in script_artifacts
            ],
            "capability_manifest": (
                dict(capability_manifest) if capability_manifest else None
            ),
        }
    )
    return TrustPacketProjectionFreshness(
        status=freshness_state.status,
        last_refreshed_at=last_refreshed_at,
        stale_after=freshness_state.stale_after,
        etag=etag,
    )


def _validation_message(validation: TrustPacketValidationResult) -> str | None:
    return validation.issues[0].message if validation.issues else None


def _stale_after(projection_input: TrustPacketProjectionInput) -> datetime:
    if _has_future_refresh_timestamp(projection_input):
        return projection_input.now
    return projection_input.last_refreshed_at + timedelta(
        seconds=projection_input.cache_ttl_seconds
    )


def _freshness_status(
    projection_input: TrustPacketProjectionInput,
    stale_after: datetime,
) -> ProjectionFreshnessStatus:
    if (
        projection_input.github_unavailable
        or projection_input.check_status == ProjectionCheckStatus.UNAVAILABLE
    ):
        return ProjectionFreshnessStatus.GITHUB_UNAVAILABLE
    if _has_future_refresh_timestamp(projection_input):
        return ProjectionFreshnessStatus.STALE
    if projection_input.now >= stale_after:
        return ProjectionFreshnessStatus.STALE
    return ProjectionFreshnessStatus.FRESH


def _has_future_refresh_timestamp(
    projection_input: TrustPacketProjectionInput,
) -> bool:
    return projection_input.last_refreshed_at > projection_input.now


def _effective_last_refreshed_at(
    projection_input: TrustPacketProjectionInput,
) -> datetime:
    if _has_future_refresh_timestamp(projection_input):
        return projection_input.now
    return projection_input.last_refreshed_at


def _exact_head_passed(projection_input: TrustPacketProjectionInput) -> bool:
    return (
        projection_input.check_status == ProjectionCheckStatus.PASSED
        and projection_input.pr_head_sha is not None
        and projection_input.validated_head_sha == projection_input.pr_head_sha
    )


def _has_exact_head_mismatch(projection_input: TrustPacketProjectionInput) -> bool:
    return (
        projection_input.pr_head_sha is not None
        and projection_input.validated_head_sha is not None
        and projection_input.validated_head_sha != projection_input.pr_head_sha
    )


def _generation_in_progress(status: TrustPacketGenerationStatus | None) -> bool:
    return status in {
        TrustPacketGenerationStatus.QUEUED,
        TrustPacketGenerationStatus.RUNNING,
        TrustPacketGenerationStatus.CANCEL_REQUESTED,
    }


def _has_permission_denied(projection_input: TrustPacketProjectionInput) -> bool:
    return projection_input.publish_state in _PERMISSION_PUBLISH_STATES


def _has_stale_publish_state(projection_input: TrustPacketProjectionInput) -> bool:
    return projection_input.publish_state in _STALE_PUBLISH_STATES


def _has_blocking_publish_state_for_readiness(
    projection_input: TrustPacketProjectionInput,
    *,
    exact_head_passed: bool,
) -> bool:
    if _merged_exact_head_success(
        projection_input,
        exact_head_passed=exact_head_passed,
    ):
        return False
    return (
        projection_input.publish_state not in _SUCCESS_PUBLISH_STATES
        and projection_input.publish_state not in _PERMISSION_PUBLISH_STATES
        and projection_input.publish_state not in _STALE_PUBLISH_STATES
    )


def _merged_exact_head_success(
    projection_input: TrustPacketProjectionInput,
    *,
    exact_head_passed: bool,
) -> bool:
    return (
        projection_input.publish_state == GitHubPublishState.PR_MERGED
        and exact_head_passed
    )


def _has_missing_evidence(
    packet: TrustPacket,
    rows: tuple[ClaimEvidenceTestProjectionRow, ...],
) -> bool:
    return any(row.evidence_count == 0 for row in rows) or any(
        generated_test.status == TestStatus.NEEDS_SOURCE
        for generated_test in packet.tests
    )


def _has_failed_tests(packet: TrustPacket) -> bool:
    return any(
        generated_test.status == TestStatus.FAIL for generated_test in packet.tests
    )


def _has_missing_test_coverage(
    rows: tuple[ClaimEvidenceTestProjectionRow, ...],
) -> bool:
    return any(row.test_count == 0 for row in rows)


def _has_source_conflict(packet: TrustPacket) -> bool:
    return any(
        blocker.code.lower() in _SOURCE_CONFLICT_CODES for blocker in packet.blockers
    )


def _claim_evidence_test_rows(
    packet: TrustPacket,
) -> tuple[ClaimEvidenceTestProjectionRow, ...]:
    blocker_by_id = {blocker.id: blocker for blocker in packet.blockers}
    test_ids_by_claim: dict[str, list[str]] = {claim.id: [] for claim in packet.claims}
    has_failed_test_by_claim: dict[str, bool] = {
        claim.id: False for claim in packet.claims
    }
    needs_source_test_by_claim: dict[str, bool] = {
        claim.id: False for claim in packet.claims
    }
    for generated_test in packet.tests:
        for claim_id in generated_test.claim_ids:
            if claim_id not in test_ids_by_claim:
                continue
            test_ids_by_claim[claim_id].append(generated_test.id)
            if generated_test.status == TestStatus.FAIL:
                has_failed_test_by_claim[claim_id] = True
            elif generated_test.status == TestStatus.NEEDS_SOURCE:
                needs_source_test_by_claim[claim_id] = True

    rows: list[ClaimEvidenceTestProjectionRow] = []
    for claim in packet.claims:
        claim_blockers = [
            blocker_by_id[blocker_id]
            for blocker_id in claim.blocker_ids
            if blocker_id in blocker_by_id
        ]
        has_failed_test = has_failed_test_by_claim[claim.id]
        needs_source_test = needs_source_test_by_claim[claim.id]
        test_count = len(test_ids_by_claim[claim.id])
        blocker_messages = tuple(blocker.message for blocker in claim_blockers)
        if has_failed_test:
            blocker_messages += ("Trust packet tests failed",)
        if test_count == 0:
            blocker_messages += ("Trust packet test coverage is missing",)
        if needs_source_test:
            blocker_messages += ("Trust packet test needs source",)
        rows.append(
            ClaimEvidenceTestProjectionRow(
                claim_id=claim.id,
                claim_text=claim.text,
                evidence_count=len(claim.evidence_ids),
                test_count=test_count,
                blocker_count=len(blocker_messages),
                status=_row_status(
                    claim.evidence_ids,
                    claim_blockers,
                    has_failed_test,
                    test_count == 0,
                    needs_source_test,
                ),
                blocker_messages=blocker_messages,
            )
        )
    return tuple(rows)


def _row_status(
    evidence_ids: list[str],
    blockers: Sequence[ReviewBlocker],
    has_failed_test: bool,
    has_missing_test_coverage: bool,
    needs_source_test: bool,
) -> ReadinessStatus:
    blocker_codes = {blocker.code.lower() for blocker in blockers}
    if has_failed_test:
        return ReadinessStatus.VALIDATION_FAILED
    if has_missing_test_coverage:
        return ReadinessStatus.VALIDATION_FAILED
    if blocker_codes & _SOURCE_CONFLICT_CODES:
        return ReadinessStatus.SOURCE_CONFLICT
    if blockers:
        return ReadinessStatus.BLOCKED
    if needs_source_test:
        return ReadinessStatus.NEEDS_SOURCE
    if not evidence_ids:
        return ReadinessStatus.NEEDS_SOURCE
    return ReadinessStatus.READY


def _ready_blockers(
    *,
    packet: TrustPacket,
    projection_input: TrustPacketProjectionInput,
    validation_is_valid: bool,
    validation_message: str | None,
    safe_pr_url: bool,
    freshness_status: ProjectionFreshnessStatus,
    exact_head_passed: bool,
    rows: tuple[ClaimEvidenceTestProjectionRow, ...],
    scan_verdict: ScanVerdictView | None = None,
) -> tuple[str, ...]:
    blockers: list[str] = []
    if _has_permission_denied(projection_input):
        blockers.append(_publish_state_message(projection_input.publish_state))
    elif _has_stale_publish_state(projection_input):
        blockers.append(_publish_state_message(projection_input.publish_state))
    elif not _merged_exact_head_success(
        projection_input,
        exact_head_passed=exact_head_passed,
    ) and _has_blocking_publish_state_for_readiness(
        projection_input,
        exact_head_passed=exact_head_passed,
    ):
        blockers.append(_publish_state_message(projection_input.publish_state))
    if not validation_is_valid:
        blockers.append(validation_message or "Trust packet validation failed")
    if _has_failed_tests(packet):
        blockers.append("Trust packet tests failed")
    if _has_missing_test_coverage(rows):
        blockers.append("Trust packet test coverage is missing")
    if _has_missing_evidence(packet, rows):
        blockers.append("Approved evidence is missing")
    if _has_source_conflict(packet):
        blockers.append("Approved sources have conflicting evidence")
    if packet.blockers:
        blockers.extend(blocker.message for blocker in packet.blockers)
    if not safe_pr_url:
        blockers.append("safe GitHub PR URL is missing")
    if freshness_status == ProjectionFreshnessStatus.GITHUB_UNAVAILABLE:
        blockers.append("GitHub projection is unavailable")
    elif _has_future_refresh_timestamp(projection_input):
        blockers.append("Projection cache timestamp is in the future")
    # ponytail: a plain age-stale cache is no longer a ready-blocker — it does
    # not gate readiness (see is_stale), only schedules a re-poll.
    if _has_exact_head_mismatch(projection_input):
        blockers.append("GitHub validation is stale for the current PR head")
    if projection_input.check_status == ProjectionCheckStatus.FAILED:
        blockers.append("GitHub exact-head validation failed")
    elif projection_input.check_status == ProjectionCheckStatus.PENDING:
        blockers.append("GitHub exact-head validation is pending")
    elif projection_input.check_status == ProjectionCheckStatus.STALE:
        blockers.append("GitHub exact-head validation is stale")
    if _generation_in_progress(projection_input.generation_status):
        blockers.append("Draft generation is still in progress")
    elif projection_input.generation_status == TrustPacketGenerationStatus.CANCELLED:
        blockers.append("Draft generation was cancelled")
    elif projection_input.generation_status in {
        TrustPacketGenerationStatus.FAILED,
        TrustPacketGenerationStatus.DEADLINE_EXCEEDED,
    }:
        blockers.append("Draft generation failed")
    elif projection_input.generation_status != TrustPacketGenerationStatus.SUCCEEDED:
        blockers.append("Draft generation has not succeeded")
    if not exact_head_passed:
        blockers.append("GitHub exact-head validation has not passed")
    if scan_verdict is not None and scan_verdict.is_flagged:
        blockers.append("Generated action script failed the safety scan")

    return tuple(dict.fromkeys(blockers))


def _publish_state_message(publish_state: GitHubPublishState) -> str:
    match publish_state:
        case GitHubPublishState.STALE_HEAD:
            return "GitHub PR head is stale"
        case GitHubPublishState.LOCKED:
            return "GitHub publish is locked"
        case GitHubPublishState.UNSAFE_PR_URL:
            return "safe GitHub PR URL is missing"
        case GitHubPublishState.PERMISSION_DENIED:
            return "GitHub permission is denied"
        case GitHubPublishState.APP_UNINSTALLED:
            return "GitHub app is uninstalled"
        case GitHubPublishState.ACTIONS_DISABLED:
            return "GitHub Actions are disabled"
        case GitHubPublishState.RATE_LIMITED:
            return "GitHub rate limit is blocking projection"
        case GitHubPublishState.PR_CLOSED:
            return "GitHub PR is closed"
        case GitHubPublishState.PR_MERGED:
            return "GitHub PR is merged"
        case GitHubPublishState.BRANCH_DELETED:
            return "GitHub PR branch was deleted"
        case GitHubPublishState.REPO_MOVED:
            return "GitHub repository moved"
        case GitHubPublishState.PR_INACCESSIBLE:
            return "GitHub PR is inaccessible"
        case GitHubPublishState.CHECK_STALE:
            return "GitHub exact-head validation is stale"
        case _:
            return "GitHub publisher state is not ready"


def _readiness_message(
    readiness: ReadinessStatus,
    ready_blockers: tuple[str, ...],
) -> str:
    status_messages = {
        ReadinessStatus.READY: ("Trust packet is ready for review",),
        ReadinessStatus.PERMISSION_DENIED: (
            "GitHub permission is denied",
            "GitHub app is uninstalled",
        ),
        ReadinessStatus.VALIDATION_FAILED: (
            "GitHub exact-head validation failed",
            "Trust packet tests failed",
            "Trust packet test coverage is missing",
            "Trust packet validation failed",
            "Draft generation failed",
        ),
        ReadinessStatus.NEEDS_SOURCE: ("Approved evidence is missing",),
        ReadinessStatus.SOURCE_CONFLICT: (
            "Approved sources have conflicting evidence",
        ),
        ReadinessStatus.STALE: (
            "GitHub validation is stale for the current PR head",
            "GitHub projection is unavailable",
            "Projection cache timestamp is in the future",
            "Projection cache is stale",
            "GitHub PR head is stale",
            "GitHub exact-head validation is stale",
        ),
        ReadinessStatus.CI_PENDING: ("GitHub exact-head validation is pending",),
        ReadinessStatus.GENERATION_IN_PROGRESS: (
            "Draft generation is still in progress",
        ),
        ReadinessStatus.DRAFT: ("Draft generation has not succeeded",),
    }
    for message in status_messages.get(readiness, ()):
        if readiness == ReadinessStatus.READY or message in ready_blockers:
            return message
    if ready_blockers:
        return ready_blockers[0]
    return "Trust packet is not ready for review"


def _projection_etag(payload: Mapping[str, object]) -> str:
    encoded = json.dumps(
        _normalize_for_etag(payload),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def _normalize_for_etag(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Mapping):
        return {key: _normalize_for_etag(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_normalize_for_etag(item) for item in value]
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    return value
