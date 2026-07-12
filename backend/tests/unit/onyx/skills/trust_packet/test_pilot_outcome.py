from __future__ import annotations

import pytest
from pydantic import ValidationError

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.pilot_outcome import assert_reviewed_import_allowed
from onyx.skills.trust_packet.pilot_outcome import installable_slug_for_skill
from onyx.skills.trust_packet.pilot_outcome import PilotBlockerState
from onyx.skills.trust_packet.pilot_outcome import PilotGithubMergeState
from onyx.skills.trust_packet.pilot_outcome import PilotOutcomeEvidence
from onyx.skills.trust_packet.pilot_outcome import PilotReviewerDecision
from onyx.skills.trust_packet.pilot_outcome import PilotRuntimeTestStatus
from onyx.skills.trust_packet.pilot_outcome import validate_pilot_outcome

BASE_OUTCOME = {
    "skill_slug": "refund_eligibility",
    "source_bundle_hash": (
        "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
    ),
    "pr_url": "https://github.com/swish/agent-skills/pull/17",
    "pr_head_sha": "a" * 40,
    "validated_head_sha": "a" * 40,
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


def test_pilot_outcome_accepts_merged_exact_head_runtime_result() -> None:
    outcome = PilotOutcomeEvidence.model_validate(BASE_OUTCOME)

    validated = validate_pilot_outcome(outcome)

    assert validated.reviewer_decision == PilotReviewerDecision.MERGED
    assert validated.github_merge_state == PilotGithubMergeState.MERGED
    assert validated.blocker_state == PilotBlockerState.NONE
    assert validated.runtime_test_status == PilotRuntimeTestStatus.PASSED
    assert validated.runtime_test_owner == "swish"
    assert assert_reviewed_import_allowed(validated) is None


def test_reviewed_import_blocks_when_exact_head_validation_does_not_match() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "validated_head_sha": "b" * 40}
    )

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        assert_reviewed_import_allowed(outcome)


@pytest.mark.parametrize(
    "field,value",
    [
        ("pr_head_sha", "a" * 39),
        ("pr_head_sha", "A" * 40),
        ("validated_head_sha", "b" * 41),
        ("validated_head_sha", "B" * 40),
    ],
)
def test_pilot_outcome_requires_full_lowercase_git_shas(
    field: str,
    value: str,
) -> None:
    with pytest.raises(ValidationError):
        PilotOutcomeEvidence.model_validate({**BASE_OUTCOME, field: value})


def test_reviewed_import_blocks_when_swish_runtime_result_is_missing() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "runtime_test_status": "not_run"}
    )

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        assert_reviewed_import_allowed(outcome)


def test_rejected_outcome_records_without_import_eligibility() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {
            **BASE_OUTCOME,
            "reviewer_decision": "rejected",
            "github_merge_state": "closed_unmerged",
            "blocker_state": "blocked",
            "runtime_test_status": "blocked",
            "runtime_test_notes": "Reviewer rejected because a blocker remained.",
        }
    )

    validated = validate_pilot_outcome(outcome)

    assert validated.reviewer_decision == PilotReviewerDecision.REJECTED
    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        assert_reviewed_import_allowed(validated)


def test_pilot_outcome_invalid_when_merged_decision_has_open_pr() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "github_merge_state": "open"}
    )

    with pytest.raises(OnyxError, match="TP_PILOT_OUTCOME_INVALID"):
        validate_pilot_outcome(outcome)


def test_pilot_outcome_invalid_when_runtime_profile_is_not_elevenlabs() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "runtime_profile": "other_runtime"}
    )

    with pytest.raises(OnyxError, match="TP_PILOT_OUTCOME_INVALID"):
        validate_pilot_outcome(outcome)


def test_pilot_outcome_invalid_when_runtime_owner_is_not_swish() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "runtime_test_owner": "operator"}
    )

    with pytest.raises(OnyxError, match="TP_PILOT_OUTCOME_INVALID"):
        validate_pilot_outcome(outcome)


def test_reviewed_import_blocks_invalid_runtime_owner_with_import_error() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "runtime_test_owner": "operator"}
    )

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        assert_reviewed_import_allowed(outcome)


def test_installable_slug_maps_trust_packet_underscore_to_skill_slug() -> None:
    assert installable_slug_for_skill("refund_eligibility") == "refund-eligibility"


def test_pilot_outcome_accepts_send_discount_offer_whatsapp_runtime_owner() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {
            **BASE_OUTCOME,
            "skill_slug": "send_discount_offer",
            "pr_url": "https://github.com/parthgupta812/Skills/pull/21",
            "runtime_profile": "whatsapp",
            "runtime_test_owner": "runtime-owner@example.com",
            "runtime_test_notes": (
                "Server verified GitHub review, exact-head checks, approved "
                "source evidence, and WhatsApp runtime owner metadata."
            ),
        }
    )

    validated = validate_pilot_outcome(outcome)

    assert validated.skill_slug == "send_discount_offer"
    assert validated.runtime_profile == "whatsapp"
    assert validated.runtime_test_owner == "runtime-owner@example.com"
    assert assert_reviewed_import_allowed(validated) is None


def test_pilot_outcome_rejects_wrong_runtime_for_send_discount_offer() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {
            **BASE_OUTCOME,
            "skill_slug": "send_discount_offer",
            "runtime_profile": "elevenlabs",
            "runtime_test_owner": "runtime-owner@example.com",
        }
    )

    with pytest.raises(OnyxError, match="TP_PILOT_OUTCOME_INVALID"):
        validate_pilot_outcome(outcome)


def test_pilot_outcome_keeps_refund_runtime_regression() -> None:
    outcome = PilotOutcomeEvidence.model_validate(
        {**BASE_OUTCOME, "runtime_profile": "whatsapp"}
    )

    with pytest.raises(OnyxError, match="TP_PILOT_OUTCOME_INVALID"):
        validate_pilot_outcome(outcome)


def test_pilot_outcome_rejects_runtime_owner_with_whitespace_junk() -> None:
    with pytest.raises(ValidationError):
        PilotOutcomeEvidence.model_validate(
            {**BASE_OUTCOME, "runtime_test_owner": "runtime owner@example.com"}
        )


@pytest.mark.parametrize(
    "runtime_test_owner",
    [
        "a.@domain.com",
        "a..b@domain.com",
        "user@-domain-.com",
    ],
)
def test_pilot_outcome_rejects_malformed_runtime_owner_email(
    runtime_test_owner: str,
) -> None:
    with pytest.raises(ValidationError):
        PilotOutcomeEvidence.model_validate(
            {**BASE_OUTCOME, "runtime_test_owner": runtime_test_owner}
        )
