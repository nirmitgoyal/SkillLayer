"""Strict request/result models for trust-packet authoring."""

from __future__ import annotations

import re
from datetime import datetime
from datetime import UTC
from enum import StrEnum
from typing import Any
from typing import Mapping
from typing import Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator
from pydantic_core import PydanticCustomError

from onyx.skills.trust_packet.errors import TrustPacketErrorOwner
from onyx.skills.trust_packet.slack_source_intake import SLACK_CHANNEL_ID_PATTERN
from onyx.skills.trust_packet.slack_source_intake import SLACK_MESSAGE_TS_PATTERN
from onyx.skills.trust_packet.slack_source_intake import SLACK_WORKSPACE_DOMAIN_PATTERN
from onyx.skills.trust_packet.slack_source_intake import SlackSourceInput

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"
AUTHORING_SOURCE_INPUT_COUNT_ERROR_TYPE = "authoring_source_input_count"

SUPPORTED_SKILL_SLUG = "send_discount_offer"
SUPPORTED_STRUCTURE_REFERENCE_SLUG = "refund_eligibility"
SUPPORTED_RUNTIME_PROFILE = "whatsapp"
DEFAULT_STRUCTURE_REFERENCE_SUFFIX = "_policy"


class TrustPacketAuthoringBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        copied = super().model_copy(update=update, deep=deep)
        if update is None:
            return copied
        return self.__class__.model_validate(copied.model_dump(mode="python"))


class TrustPacketAuthoringState(StrEnum):
    MISSING_INFO = "missing_info"
    PERMISSION_DENIED = "permission_denied"
    SOURCE_REJECTED = "source_rejected"
    CANDIDATE_SELECTION_REQUIRED = "candidate_selection_required"
    QUEUED = "queued"
    GENERATING = "generating"
    VALIDATION_FAILED = "validation_failed"
    PUBLISH_BLOCKED = "publish_blocked"
    STALE_HEAD = "stale_head"
    PR_READY = "pr_ready"
    PROJECTION_FAILED = "projection_failed"
    RUNTIME_LOCKED = "runtime_locked"


class TrustPacketDeterministicExpectedBehavior(StrEnum):
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    NEEDS_ESCALATION = "needs_escalation"


class TrustPacketAuthoringSourceMode(StrEnum):
    APPROVED_SOURCE_BUNDLE_HASH = "approved_source_bundle_hash"
    EXPLICIT_SLACK_MESSAGE_BUNDLE = "explicit_slack_message_bundle"
    SLACK_CHANNEL_CANDIDATE = "slack_channel_candidate"


class SlackSkillDiscoveryStatus(StrEnum):
    CANDIDATES_READY = "candidates_ready"
    NO_CANDIDATES = "no_candidates"
    CHANNEL_NOT_FOUND = "channel_not_found"
    AMBIGUOUS_CHANNEL = "ambiguous_channel"
    ACCESS_DENIED = "access_denied"


class TrustPacketPublishIntent(StrEnum):
    DRAFT_PR_REVIEW = "draft_pr_review"


class TrustPacketAuthoringRoleMetadata(TrustPacketAuthoringBase):
    source_approver: str = Field(min_length=1)
    business_approver: str = Field(min_length=1)
    technical_reviewer: str = Field(min_length=1)
    runtime_owner: str = Field(min_length=1)


class TrustPacketDeterministicTestExample(TrustPacketAuthoringBase):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    expected_behavior: TrustPacketDeterministicExpectedBehavior
    summary: str = Field(min_length=1)


class TrustPacketSlackSourceBundleInput(TrustPacketAuthoringBase):
    approved_channel_id: str | None = Field(
        default=None,
        pattern=SLACK_CHANNEL_ID_PATTERN,
    )
    approved_channel_name: str | None = Field(default=None, min_length=1)
    sources: tuple[SlackSourceInput, ...] = Field(min_length=1)
    include_author_metadata: bool = False
    expires_at: str | None = Field(default=None, min_length=1)


class SlackWorkspaceReference(TrustPacketAuthoringBase):
    workspace_id: str | None = Field(default=None, min_length=1)
    workspace_domain: str = Field(
        min_length=1,
        pattern=SLACK_WORKSPACE_DOMAIN_PATTERN,
    )


class SlackChannelReference(TrustPacketAuthoringBase):
    channel_id: str | None = Field(default=None, pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_reference(self) -> Self:
        # Use XOR semantics: identify a channel by stable ID or by name, never both.
        if (self.channel_id is None) == (self.channel_name is None):
            raise ValueError("exactly one of channel_id or channel_name is required")
        return self


class SlackDiscoveryTimeWindow(TrustPacketAuthoringBase):
    start_at: str | None = Field(default=None, min_length=1)
    end_at: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_window(self) -> Self:
        start_at = (
            _parse_discovery_datetime(self.start_at, "start_at")
            if self.start_at is not None
            else None
        )
        end_at = (
            _parse_discovery_datetime(self.end_at, "end_at")
            if self.end_at is not None
            else None
        )
        if start_at is not None and end_at is not None and start_at > end_at:
            raise ValueError("start_at must be before or equal to end_at")
        return self


class SlackSkillDiscoveryEvidenceRef(TrustPacketAuthoringBase):
    rank: int = Field(ge=1)
    source_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    channel_id: str = Field(pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)
    message_ts: str = Field(pattern=SLACK_MESSAGE_TS_PATTERN)
    permalink: str | None = Field(default=None, min_length=1)
    content_hash: str = Field(pattern=HASH_PATTERN)
    excerpt: str = Field(min_length=1)
    summary: str = Field(min_length=1)


class SlackSkillCandidate(TrustPacketAuthoringBase):
    candidate_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    structure_reference_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    skill_summary: str = Field(min_length=1)
    likely_trigger: str = Field(min_length=1)
    required_inputs: tuple[str, ...] = Field(min_length=1)
    runtime_hint: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_refs: tuple[SlackSkillDiscoveryEvidenceRef, ...] = Field(min_length=1)


class SlackSkillDiscoveryRequest(TrustPacketAuthoringBase):
    channel: SlackChannelReference
    workspace: SlackWorkspaceReference | None = None
    time_window: SlackDiscoveryTimeWindow | None = None
    skill_hint: str | None = Field(default=None, min_length=1)


class SlackSkillDiscoveryResult(TrustPacketAuthoringBase):
    state: SlackSkillDiscoveryStatus
    channel_id: str | None = Field(default=None, pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)
    workspace_domain: str | None = Field(
        default=None,
        min_length=1,
        pattern=SLACK_WORKSPACE_DOMAIN_PATTERN,
    )
    documents_considered: int = Field(ge=0)
    candidates: tuple[SlackSkillCandidate, ...] = ()


class TrustPacketSlackCandidateSelectionInput(TrustPacketAuthoringBase):
    discovery_request: SlackSkillDiscoveryRequest
    candidate: SlackSkillCandidate


def default_authoring_role_metadata() -> TrustPacketAuthoringRoleMetadata:
    return TrustPacketAuthoringRoleMetadata(
        source_approver="source-approver",
        business_approver="business-approver",
        technical_reviewer="technical-reviewer",
        runtime_owner="runtime-owner",
    )


def default_required_customer_fields() -> tuple[str, ...]:
    return (
        "customer_id",
        "market",
        "whatsapp_consent",
        "offer_history",
        "checkout_context",
    )


def slugify_authoring_identifier(
    text: str, *, fallback: str = "generated_skill"
) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or fallback


def humanize_skill_slug(skill_slug: str) -> str:
    parts = [part for part in skill_slug.replace("-", "_").split("_") if part]
    if not parts:
        return "Generated Skill"
    return " ".join(part.capitalize() for part in parts)


def default_structure_reference_slug(skill_slug: str) -> str:
    return f"{skill_slug}{DEFAULT_STRUCTURE_REFERENCE_SUFFIX}"


def default_deterministic_tests() -> tuple[TrustPacketDeterministicTestExample, ...]:
    return (
        TrustPacketDeterministicTestExample(
            id="eligible-approved-campaign",
            name="Eligible customer",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.ELIGIBLE,
            summary=(
                "the customer matches the approved offer segment and has valid "
                "outreach consent"
            ),
        ),
        TrustPacketDeterministicTestExample(
            id="ineligible-duplicate-offer",
            name="Duplicate offer",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.INELIGIBLE,
            summary="the customer already has an active or recently used offer",
        ),
        TrustPacketDeterministicTestExample(
            id="needs-escalation-missing-consent",
            name="Missing consent",
            expected_behavior=(
                TrustPacketDeterministicExpectedBehavior.NEEDS_ESCALATION
            ),
            summary="required WhatsApp or outreach consent is missing",
        ),
        TrustPacketDeterministicTestExample(
            id="eligible-active-window",
            name="Active campaign window",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.ELIGIBLE,
            summary="the customer qualifies while the approved offer window is active",
        ),
        TrustPacketDeterministicTestExample(
            id="ineligible-expired-window",
            name="Expired campaign window",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.INELIGIBLE,
            summary="the approved offer window has expired before evaluation",
        ),
    )


def default_behavior_summary(skill_name: str) -> str:
    return (
        f"Use this Skill Folder to evaluate {skill_name.strip()} decisions "
        "using only approved source evidence."
    )


def default_decision_rules(
    deterministic_tests: tuple[TrustPacketDeterministicTestExample, ...],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            _claim_text_for_test_case(test_case) for test_case in deterministic_tests
        )
    )


def default_escalation_notes(
    deterministic_tests: tuple[TrustPacketDeterministicTestExample, ...],
) -> tuple[str, ...]:
    notes = tuple(
        dict.fromkeys(
            f"Escalate when {_sentence_fragment(test_case.summary)}."
            for test_case in deterministic_tests
            if test_case.expected_behavior
            == TrustPacketDeterministicExpectedBehavior.NEEDS_ESCALATION
        )
    )
    if notes:
        return notes
    return ("Escalate when required decision inputs are missing or conflicting.",)


def default_runtime_install_instructions() -> str:
    return (
        "Keep the generated Skill Folder review-only until reviewed/import "
        "verification is recorded."
    )


def default_runtime_test_instructions(skill_name: str) -> str:
    return (
        f"Run the deterministic `{skill_name}` cases outside skiLLayer and "
        "confirm the returned decision, reasons, and blockers."
    )


def default_runtime_guidance_lines(
    skill_name: str,
    runtime_profile: str,
) -> tuple[str, ...]:
    runtime_display = runtime_profile.replace("_", " ")
    return (
        f"The {runtime_display} runtime receives structured inputs for {skill_name}.",
        "The skill returns a reviewer-safe decision together with reasons or blockers.",
        "Do not activate the runtime until reviewed/import verification is complete.",
    )


class TrustPacketAuthoringIntentRequest(TrustPacketAuthoringBase):
    skill_name: str | None = Field(default=None, min_length=1)
    skill_slug: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    structure_reference_slug: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    runtime_profile: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    source_bundle_hash: str | None = Field(default=None, pattern=HASH_PATTERN)
    slack_source_bundle: TrustPacketSlackSourceBundleInput | None = None
    slack_channel_discovery: SlackSkillDiscoveryRequest | None = None
    slack_candidate_selection: TrustPacketSlackCandidateSelectionInput | None = None

    @model_validator(mode="after")
    def _validate_source_input(self) -> Self:
        source_inputs = (
            self.source_bundle_hash is not None,
            self.slack_source_bundle is not None,
            self.slack_channel_discovery is not None,
            self.slack_candidate_selection is not None,
        )
        if sum(source_inputs) != 1:
            raise PydanticCustomError(
                AUTHORING_SOURCE_INPUT_COUNT_ERROR_TYPE,
                "Exactly one approved authoring source input is required.",
            )
        return self


class TrustPacketAuthoringRequest(TrustPacketAuthoringBase):
    skill_name: str | None = Field(default=None, min_length=1)
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str | None = Field(default=None, pattern=HASH_PATTERN)
    slack_source_bundle: TrustPacketSlackSourceBundleInput | None = None
    source_mode: TrustPacketAuthoringSourceMode = (
        TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
    )
    discovery_candidate_id: str | None = Field(default=None, min_length=1)
    structure_reference_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    runtime_profile: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    role_metadata: TrustPacketAuthoringRoleMetadata
    behavior_summary: str | None = Field(default=None, min_length=1)
    decision_rules: tuple[str, ...] = ()
    escalation_notes: tuple[str, ...] = ()
    required_customer_fields: tuple[str, ...] = Field(min_length=1)
    deterministic_tests: tuple[TrustPacketDeterministicTestExample, ...] = Field(
        min_length=5
    )
    edge_cases: tuple[str, ...] = ()
    runtime_install_instructions: str | None = Field(default=None, min_length=1)
    runtime_test_instructions: str | None = Field(default=None, min_length=1)
    runtime_guidance_lines: tuple[str, ...] = ()
    publish_intent: TrustPacketPublishIntent

    @model_validator(mode="after")
    def _validate_request(self) -> Self:
        if self.source_bundle_hash is None and self.slack_source_bundle is None:
            raise ValueError("source_bundle_hash or slack_source_bundle is required")
        if self.source_bundle_hash is not None and self.slack_source_bundle is not None:
            raise ValueError("exactly one source input is required")

        if (
            self.source_mode
            == TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
            and self.source_bundle_hash is None
            and self.slack_source_bundle is not None
        ):
            object.__setattr__(
                self,
                "source_mode",
                TrustPacketAuthoringSourceMode.EXPLICIT_SLACK_MESSAGE_BUNDLE,
            )
        if (
            self.source_mode
            == TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
            and self.source_bundle_hash is not None
            and self.discovery_candidate_id is not None
        ):
            object.__setattr__(
                self,
                "source_mode",
                TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE,
            )

        if (
            self.source_mode
            == TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
            and self.source_bundle_hash is None
        ):
            raise ValueError(
                "approved_source_bundle_hash mode requires source_bundle_hash"
            )
        if (
            self.source_mode
            == TrustPacketAuthoringSourceMode.EXPLICIT_SLACK_MESSAGE_BUNDLE
            and self.slack_source_bundle is None
        ):
            raise ValueError(
                "explicit_slack_message_bundle mode requires slack_source_bundle"
            )
        if self.source_mode == TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE:
            if self.source_bundle_hash is None:
                raise ValueError(
                    "slack_channel_candidate mode requires source_bundle_hash"
                )
            if self.discovery_candidate_id is None:
                raise ValueError(
                    "slack_channel_candidate mode requires discovery_candidate_id"
                )

        covered_statuses = {
            test_case.expected_behavior for test_case in self.deterministic_tests
        }
        missing_statuses = sorted(
            {
                TrustPacketDeterministicExpectedBehavior.ELIGIBLE,
                TrustPacketDeterministicExpectedBehavior.INELIGIBLE,
                TrustPacketDeterministicExpectedBehavior.NEEDS_ESCALATION,
            }
            - covered_statuses
        )
        if missing_statuses:
            raise ValueError(
                "deterministic_tests must cover "
                + ", ".join(status.value for status in missing_statuses)
            )

        if self.skill_name is None:
            object.__setattr__(self, "skill_name", humanize_skill_slug(self.skill_slug))
        if self.behavior_summary is None:
            object.__setattr__(
                self,
                "behavior_summary",
                default_behavior_summary(self.skill_name or self.skill_slug),
            )
        if not self.decision_rules:
            object.__setattr__(
                self,
                "decision_rules",
                default_decision_rules(self.deterministic_tests),
            )
        if not self.escalation_notes:
            object.__setattr__(
                self,
                "escalation_notes",
                default_escalation_notes(self.deterministic_tests),
            )
        if self.runtime_install_instructions is None:
            object.__setattr__(
                self,
                "runtime_install_instructions",
                default_runtime_install_instructions(),
            )
        if self.runtime_test_instructions is None:
            object.__setattr__(
                self,
                "runtime_test_instructions",
                default_runtime_test_instructions(self.skill_name or self.skill_slug),
            )
        if not self.runtime_guidance_lines:
            object.__setattr__(
                self,
                "runtime_guidance_lines",
                default_runtime_guidance_lines(
                    self.skill_name or self.skill_slug,
                    self.runtime_profile,
                ),
            )

        return self

    @property
    def deterministic_test_ids(self) -> tuple[str, ...]:
        return tuple(test_case.id for test_case in self.deterministic_tests)


class TrustPacketAuthoringResult(TrustPacketAuthoringBase):
    state: TrustPacketAuthoringState
    human_message: str = Field(min_length=1)
    next_action: str = Field(min_length=1)
    issue_code: str = Field(min_length=1)
    retryable: bool
    owner: TrustPacketErrorOwner
    run_id: str | None = None
    selected_candidate_id: str | None = None
    source_bundle_hash: str | None = Field(default=None, pattern=HASH_PATTERN)
    pr_url: str | None = None
    projection_url: str | None = None
    discovery: SlackSkillDiscoveryResult | None = None


def serialize_authoring_result(result: TrustPacketAuthoringResult) -> str:
    return result.model_dump_json()


def llm_facing_authoring_message(result: TrustPacketAuthoringResult) -> str:
    links: list[str] = []
    if result.projection_url is not None:
        links.append(f"Skills tab URL: {result.projection_url}")
    if result.pr_url is not None:
        links.append(f"Draft PR URL: {result.pr_url}")
    link_suffix = " " + " ".join(links) if links else ""
    discovery_suffix = ""
    if result.discovery is not None and result.discovery.candidates:
        discovery_suffix = " Candidates: " + ", ".join(
            candidate.title for candidate in result.discovery.candidates[:3]
        )
    return (
        f"[{result.state.value}] {result.human_message} "
        f"Next action: {result.next_action}{discovery_suffix}{link_suffix}"
    )


def _claim_text_for_test_case(
    test_case: TrustPacketDeterministicTestExample,
) -> str:
    prefix = {
        TrustPacketDeterministicExpectedBehavior.ELIGIBLE: "Eligible when",
        TrustPacketDeterministicExpectedBehavior.INELIGIBLE: "Ineligible when",
        TrustPacketDeterministicExpectedBehavior.NEEDS_ESCALATION: "Escalate when",
    }[test_case.expected_behavior]
    return f"{prefix} {_sentence_fragment(test_case.summary)}."


def _sentence_fragment(text: str) -> str:
    stripped = text.strip()
    return stripped.rstrip(".!?")


def _parse_discovery_datetime(value: str, field_name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field_name} must be an ISO datetime") from None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


__all__ = [
    "default_authoring_role_metadata",
    "default_behavior_summary",
    "default_decision_rules",
    "default_deterministic_tests",
    "default_escalation_notes",
    "default_required_customer_fields",
    "default_runtime_guidance_lines",
    "default_runtime_install_instructions",
    "default_runtime_test_instructions",
    "default_structure_reference_slug",
    "humanize_skill_slug",
    "llm_facing_authoring_message",
    "serialize_authoring_result",
    "SlackChannelReference",
    "SlackDiscoveryTimeWindow",
    "SlackSkillCandidate",
    "SlackSkillDiscoveryEvidenceRef",
    "SlackSkillDiscoveryRequest",
    "SlackSkillDiscoveryResult",
    "SlackSkillDiscoveryStatus",
    "SlackWorkspaceReference",
    "slugify_authoring_identifier",
    "SUPPORTED_RUNTIME_PROFILE",
    "SUPPORTED_SKILL_SLUG",
    "SUPPORTED_STRUCTURE_REFERENCE_SLUG",
    "TrustPacketAuthoringIntentRequest",
    "TrustPacketAuthoringRequest",
    "TrustPacketAuthoringResult",
    "TrustPacketAuthoringRoleMetadata",
    "TrustPacketAuthoringSourceMode",
    "TrustPacketAuthoringState",
    "TrustPacketDeterministicExpectedBehavior",
    "TrustPacketDeterministicTestExample",
    "TrustPacketPublishIntent",
    "TrustPacketSlackCandidateSelectionInput",
    "TrustPacketSlackSourceBundleInput",
]
