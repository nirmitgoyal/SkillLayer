"""Pilot outcome evidence and reviewed/import gate rules."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.bundle import check_slug
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.projection import ProjectionCheckStatus

_HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"
_GIT_SHA_PATTERN = r"^[a-f0-9]{40}$"
_RUNTIME_TEST_OWNER_PATTERN = (
    r"^(?:[a-z0-9][a-z0-9_-]*|"
    r"[a-z0-9][a-z0-9_-]*(?:\.[a-z0-9_-]+)*@"
    r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})$"
)


class PilotReviewerDecision(StrEnum):
    MERGED = "merged"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class PilotGithubMergeState(StrEnum):
    MERGED = "merged"
    CLOSED_UNMERGED = "closed_unmerged"
    OPEN = "open"


class PilotBlockerState(StrEnum):
    NONE = "none"
    BLOCKED = "blocked"
    NEEDS_SOURCE = "needs_source"
    VALIDATION_FAILED = "validation_failed"
    STALE = "stale"


class PilotRuntimeTestStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"
    NOT_RUN = "not_run"


class RuntimeOwnerPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    runtime_profile: str
    fixed_owner: str | None = None


_RUNTIME_POLICY_BY_SKILL = {
    "refund_eligibility": RuntimeOwnerPolicy(
        runtime_profile="elevenlabs",
        fixed_owner="swish",
    ),
    "send_discount_offer": RuntimeOwnerPolicy(
        runtime_profile="whatsapp",
    ),
}


class PilotOutcomeEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str = Field(pattern=_HASH_PATTERN)
    pr_url: str = Field(pattern=r"^https://github\.com/[^/]+/[^/]+/pull/[1-9][0-9]*$")
    pr_head_sha: str = Field(pattern=_GIT_SHA_PATTERN)
    validated_head_sha: str = Field(pattern=_GIT_SHA_PATTERN)
    check_status: ProjectionCheckStatus
    reviewer_email: str = Field(min_length=3)
    reviewer_decision: PilotReviewerDecision
    github_merge_state: PilotGithubMergeState
    blocker_state: PilotBlockerState
    runtime_profile: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    runtime_test_status: PilotRuntimeTestStatus
    runtime_test_owner: str = Field(pattern=_RUNTIME_TEST_OWNER_PATTERN)
    runtime_test_notes: str = Field(min_length=1)


def validate_pilot_outcome(outcome: PilotOutcomeEvidence) -> PilotOutcomeEvidence:
    runtime_policy = _RUNTIME_POLICY_BY_SKILL.get(outcome.skill_slug)
    if runtime_policy is None:
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    if outcome.runtime_profile != runtime_policy.runtime_profile:
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    if (
        runtime_policy.fixed_owner is not None
        and outcome.runtime_test_owner != runtime_policy.fixed_owner
    ):
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    if (
        outcome.reviewer_decision == PilotReviewerDecision.MERGED
        and outcome.github_merge_state != PilotGithubMergeState.MERGED
    ):
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    if (
        outcome.github_merge_state == PilotGithubMergeState.MERGED
        and outcome.reviewer_decision != PilotReviewerDecision.MERGED
    ):
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    if not outcome.runtime_test_notes.strip():
        raise onyx_error_for("TP_PILOT_OUTCOME_INVALID")
    return outcome


def installable_slug_for_skill(skill_slug: str) -> str:
    installable_slug = skill_slug.replace("_", "-")
    check_slug(installable_slug)
    return installable_slug


def assert_reviewed_import_allowed(outcome: PilotOutcomeEvidence) -> None:
    try:
        validate_pilot_outcome(outcome)
    except OnyxError:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED") from None
    if outcome.reviewer_decision != PilotReviewerDecision.MERGED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if outcome.github_merge_state != PilotGithubMergeState.MERGED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if outcome.blocker_state != PilotBlockerState.NONE:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if outcome.check_status != ProjectionCheckStatus.PASSED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if outcome.pr_head_sha != outcome.validated_head_sha:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    if outcome.runtime_test_status != PilotRuntimeTestStatus.PASSED:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
