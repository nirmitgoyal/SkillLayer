"""Strict Phase 5 authoring lifecycle payloads and helpers."""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import cast
from typing import Literal
from typing import Mapping
from urllib.parse import urlencode

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator

from onyx.configs.app_configs import TRUST_PACKET_ACTION_CODEGEN_ENABLED
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.github_install import get_github_install
from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.action_codegen import generate_action_script
from onyx.skills.trust_packet.artifact_specs import DraftEvidenceInput
from onyx.skills.trust_packet.artifact_specs import DraftPilotCaseInput
from onyx.skills.trust_packet.artifact_specs import DraftPolicyClaimInput
from onyx.skills.trust_packet.artifact_specs import DraftReviewCopy
from onyx.skills.trust_packet.artifact_specs import DraftRuntimeProfileSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillArtifactSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillBehaviorSpec
from onyx.skills.trust_packet.artifacts import _placeholder_capability_manifest
from onyx.skills.trust_packet.artifacts import _placeholder_script_spec
from onyx.skills.trust_packet.authoring_schema import default_behavior_summary
from onyx.skills.trust_packet.authoring_schema import default_decision_rules
from onyx.skills.trust_packet.authoring_schema import default_escalation_notes
from onyx.skills.trust_packet.authoring_schema import default_runtime_guidance_lines
from onyx.skills.trust_packet.authoring_schema import (
    default_runtime_install_instructions,
)
from onyx.skills.trust_packet.authoring_schema import default_runtime_test_instructions
from onyx.skills.trust_packet.authoring_schema import humanize_skill_slug
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRoleMetadata
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringSourceMode
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketDeterministicExpectedBehavior,
)
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketDeterministicTestExample,
)
from onyx.skills.trust_packet.authoring_schema import TrustPacketPublishIntent
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot

AUTHORING_ARTIFACT_VERSION = "trust_packet.v1"

# OD-6 Razorpay action trigger constants (pinned; never derive from payload).
OD_6_RAZORPAY_RUNTIME_PROFILE = "payments"
OD_6_RAZORPAY_STRUCTURE_SLUG = "refund_eligibility"
OD_6_RAZORPAY_ACTION_KEY = "razorpay.refund.create"

# Catalog slugs that ARE the executable refund action: force them onto the one
# supported structure + payments runtime at payload-build time so the OD-6
# codegen trigger below fires deterministically (independent of mined runtime
# hints) and the manifest/runtime-profile invariant holds. refund_eligibility
# stays the decision skill; these slugs additionally carry scripts/refund.py.
OD_6_RAZORPAY_ACTION_SKILL_SLUGS = frozenset({"issue_refund"})

DEFAULT_AUTHORING_ARTIFACT_ROOT = Path(
    os.environ.get("TRUST_PACKET_ARTIFACT_ROOT", "/app/file-system/trust-packet")
)


class TrustPacketAuthoringLifecycleBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _resolve_payload_skill_name(
    *,
    raw_skill_name: object,
    raw_skill_slug: object,
) -> str | None:
    if isinstance(raw_skill_name, str):
        return raw_skill_name
    if isinstance(raw_skill_slug, str):
        return humanize_skill_slug(raw_skill_slug)
    return None


class TrustPacketAuthoringGenerationPayload(TrustPacketAuthoringLifecycleBase):
    artifact_version: Literal["trust_packet.v1"]
    skill_name: str | None = Field(default=None, min_length=1)
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    source_mode: TrustPacketAuthoringSourceMode = (
        TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
    )
    discovery_candidate_id: str | None = Field(default=None, min_length=1)
    structure_reference_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    runtime_profile: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    roles: TrustPacketAuthoringRoleMetadata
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
    artifact_root: str = Field(min_length=1)
    publish_target: GitHubRepoTarget
    expected_head_sha: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _populate_default_fields(cls, data: object) -> object:
        if not isinstance(data, Mapping):
            return data

        values: dict[str, object] = dict(cast(Mapping[str, object], data))

        # issue_refund IS the executable refund action: pin it to the supported
        # structure + payments runtime so the OD-6 codegen bundles
        # scripts/refund.py regardless of how the request was built (mined
        # candidate hint, manual intent, etc.). Overrides any caller-supplied
        # value for these slugs on purpose.
        if values.get("skill_slug") in OD_6_RAZORPAY_ACTION_SKILL_SLUGS:
            values["structure_reference_slug"] = OD_6_RAZORPAY_STRUCTURE_SLUG
            values["runtime_profile"] = OD_6_RAZORPAY_RUNTIME_PROFILE

        raw_skill_slug = values.get("skill_slug")
        raw_skill_name = values.get("skill_name")
        skill_name = _resolve_payload_skill_name(
            raw_skill_name=raw_skill_name,
            raw_skill_slug=raw_skill_slug,
        )
        if values.get("skill_name") is None and skill_name is not None:
            values["skill_name"] = skill_name
        if values.get("behavior_summary") is None and skill_name is not None:
            values["behavior_summary"] = default_behavior_summary(skill_name)

        deterministic_tests = _defaultable_deterministic_tests(
            values.get("deterministic_tests")
        )
        if deterministic_tests is not None:
            if not values.get("decision_rules"):
                values["decision_rules"] = default_decision_rules(deterministic_tests)
            if not values.get("escalation_notes"):
                values["escalation_notes"] = default_escalation_notes(
                    deterministic_tests
                )

        if values.get("runtime_install_instructions") is None:
            values["runtime_install_instructions"] = (
                default_runtime_install_instructions()
            )
        if values.get("runtime_test_instructions") is None and skill_name is not None:
            values["runtime_test_instructions"] = default_runtime_test_instructions(
                skill_name
            )
        raw_runtime_profile = values.get("runtime_profile")
        if (
            not values.get("runtime_guidance_lines")
            and skill_name is not None
            and isinstance(raw_runtime_profile, str)
        ):
            values["runtime_guidance_lines"] = default_runtime_guidance_lines(
                skill_name,
                raw_runtime_profile,
            )

        return values

    @model_validator(mode="after")
    def _validate_payload(self) -> TrustPacketAuthoringGenerationPayload:
        # publish_target tenant-pinning is enforced server-side by
        # reviewed_import (D-04): expected_target is resolved from the
        # active tenant's github_install row, never from this payload.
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

        return self

    @property
    def eval_case_ids(self) -> tuple[str, ...]:
        return tuple(sorted(test_case.id for test_case in self.deterministic_tests))

    @property
    def artifact_root_path(self) -> Path:
        return Path(self.artifact_root)


def _defaultable_deterministic_tests(
    raw_tests: object,
) -> tuple[TrustPacketDeterministicTestExample, ...] | None:
    if raw_tests is None or isinstance(raw_tests, str):
        return None
    if not isinstance(raw_tests, Sequence):
        return None
    try:
        return tuple(
            TrustPacketDeterministicTestExample.model_validate(raw_test)
            for raw_test in raw_tests
        )
    except (TypeError, ValueError):
        return None


def authoring_artifact_root(
    *,
    skill_slug: str,
    source_bundle_hash: str,
    base_dir: Path = DEFAULT_AUTHORING_ARTIFACT_ROOT,
) -> Path:
    return (
        base_dir / skill_slug / source_bundle_hash.removeprefix("sha256:") / skill_slug
    )


def build_authoring_generation_payload(
    *,
    request: TrustPacketAuthoringRequest,
    source_bundle_hash: str,
    artifact_root: Path | None = None,
    expected_head_sha: str | None,
) -> TrustPacketAuthoringGenerationPayload:
    resolved_artifact_root = artifact_root or authoring_artifact_root(
        skill_slug=request.skill_slug,
        source_bundle_hash=source_bundle_hash,
    )
    with get_session_with_current_tenant() as db_session:
        install = get_github_install(db_session)
    if install is None:
        raise onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")
    publish_target = GitHubRepoTarget(
        owner=install.target_owner, repo=install.target_repo
    )
    return TrustPacketAuthoringGenerationPayload(
        artifact_version=AUTHORING_ARTIFACT_VERSION,
        skill_name=request.skill_name,
        skill_slug=request.skill_slug,
        source_bundle_hash=source_bundle_hash,
        source_mode=request.source_mode,
        discovery_candidate_id=request.discovery_candidate_id,
        structure_reference_slug=request.structure_reference_slug,
        runtime_profile=request.runtime_profile,
        roles=request.role_metadata,
        behavior_summary=request.behavior_summary,
        decision_rules=request.decision_rules,
        escalation_notes=request.escalation_notes,
        required_customer_fields=request.required_customer_fields,
        deterministic_tests=request.deterministic_tests,
        edge_cases=request.edge_cases,
        runtime_install_instructions=request.runtime_install_instructions,
        runtime_test_instructions=request.runtime_test_instructions,
        runtime_guidance_lines=request.runtime_guidance_lines,
        publish_intent=request.publish_intent,
        artifact_root=str(resolved_artifact_root),
        publish_target=publish_target,
        expected_head_sha=expected_head_sha,
    )


def build_authoring_artifact_spec(
    *,
    payload: TrustPacketAuthoringGenerationPayload,
    snapshot: ApprovedSourceSnapshot,
    generated_at: str,
) -> DraftSkillArtifactSpec:
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("approved_source_snapshot.snapshot_hash is required")
    if snapshot.skill_slug != payload.skill_slug:
        raise ValueError("approved_source_snapshot.skill_slug must match skill_slug")
    if snapshot_hash != payload.source_bundle_hash:
        raise ValueError(
            "approved_source_snapshot.snapshot_hash must equal source_bundle_hash"
        )

    # OD-6: card-bounded razorpay codegen — gated behind the D-HRX flag.
    # On gate exhaustion this raises terminal TP_GENERATION_ARTIFACT_INVALID
    # and NEVER falls back to the placeholder (never-downgrade invariant).
    if (
        TRUST_PACKET_ACTION_CODEGEN_ENABLED
        and payload.runtime_profile == OD_6_RAZORPAY_RUNTIME_PROFILE
        and payload.structure_reference_slug == OD_6_RAZORPAY_STRUCTURE_SLUG
    ):
        card = get_card(OD_6_RAZORPAY_ACTION_KEY)
        script_spec, manifest_spec = generate_action_script(
            card=card, snapshot=snapshot
        )
    else:
        script_spec = _placeholder_script_spec()
        manifest_spec = _placeholder_capability_manifest(
            runtime=payload.runtime_profile
        )

    evidence = _build_evidence_inputs(payload=payload, snapshot=snapshot)
    claim_evidence_pairs = tuple(
        zip(payload.deterministic_tests, evidence, strict=True)
    )
    claims = tuple(
        DraftPolicyClaimInput(
            id=_claim_id(index=index, test_case=test_case),
            text=_claim_text_for_test_case(test_case),
            evidence_ids=(evidence_item.id,),
        )
        for index, (test_case, evidence_item) in enumerate(claim_evidence_pairs)
    )
    deterministic_tests = tuple(
        DraftPilotCaseInput(
            id=test_case.id,
            name=test_case.name,
            expected_behavior=test_case.expected_behavior.value,
            claim_ids=(_claim_id(index=index, test_case=test_case),),
            evidence_ids=(evidence_item.id,),
        )
        for index, (test_case, evidence_item) in enumerate(claim_evidence_pairs)
    )

    return DraftSkillArtifactSpec(
        skill_slug=payload.skill_slug,
        structure_reference_slug=payload.structure_reference_slug,
        approved_source_snapshot=snapshot,
        generated_at=generated_at,
        behavior=DraftSkillBehaviorSpec(
            summary=payload.behavior_summary or "",
            decision_rules=payload.decision_rules,
            escalation_notes=payload.escalation_notes,
            required_fields=payload.required_customer_fields,
        ),
        runtime_profiles=(
            DraftRuntimeProfileSpec(
                runtime=payload.runtime_profile,
                owner=payload.roles.runtime_owner,
                install_instructions=payload.runtime_install_instructions or "",
                test_instructions=payload.runtime_test_instructions or "",
                guidance_lines=payload.runtime_guidance_lines,
            ),
        ),
        scripts=(script_spec,),
        capability_manifest=manifest_spec,
        claims=claims,
        evidence=evidence,
        deterministic_tests=deterministic_tests,
        edge_cases=payload.edge_cases,
        review_copy=DraftReviewCopy(
            summary=f"Draft review packet for `{payload.skill_slug}`.",
            merge_risks=(
                "This is a draft and must not be treated as ready until "
                "GitHub validation and reviewed/import verification land "
                "in later phases.",
            ),
            reviewer_checklist=(
                "Confirm approved sources.",
                "Confirm decision rules, required fields, and deterministic tests.",
                "Confirm runtime lock and reviewer-safe output.",
            ),
            runtime_lock=(
                "Do not install or activate the skill; runtime use remains "
                "locked pending reviewed/import verification."
            ),
            next_action=(
                "Verify the approved sources, decision rules, required "
                "fields, runtime lock, and reviewer-safe output."
            ),
        ),
    )


def projection_url_for_authoring_run(
    skill_slug: str,
    source_bundle_hash: str,
    run_id: str,
) -> str:
    return f"/app/skills/{skill_slug}?{urlencode({'source_bundle_hash': source_bundle_hash, 'run_id': run_id})}"


def _build_evidence_inputs(
    *,
    payload: TrustPacketAuthoringGenerationPayload,
    snapshot: ApprovedSourceSnapshot,
) -> tuple[DraftEvidenceInput, ...]:
    evidence_items: list[DraftEvidenceInput] = []
    snapshot_entries = tuple(
        sorted(snapshot.entries, key=lambda entry: entry.identity_key)
    )
    for index, test_case in enumerate(payload.deterministic_tests):
        snapshot_entry = snapshot_entries[index % len(snapshot_entries)]
        evidence_items.append(
            DraftEvidenceInput(
                id=_evidence_id(index=index, test_case=test_case),
                source_id=snapshot_entry.source_id,
                claim_ids=(_claim_id(index=index, test_case=test_case),),
                retrieval_snippet=snapshot_entry.approved_excerpt,
                synced_at=snapshot_entry.approved_at,
                content_hash=snapshot_entry.content_hash,
            )
        )
    return tuple(evidence_items)


def _claim_id(*, index: int, test_case: TrustPacketDeterministicTestExample) -> str:
    return f"claim_{index + 1}_{_slugify_fragment(test_case.id)}"


def _evidence_id(*, index: int, test_case: TrustPacketDeterministicTestExample) -> str:
    return f"evidence_{index + 1}_{_slugify_fragment(test_case.id)}"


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


def _slugify_fragment(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "case"


__all__ = [
    "AUTHORING_ARTIFACT_VERSION",
    "DEFAULT_AUTHORING_ARTIFACT_ROOT",
    "TrustPacketAuthoringGenerationPayload",
    "TrustPacketAuthoringRoleMetadata",
    "authoring_artifact_root",
    "build_authoring_artifact_spec",
    "build_authoring_generation_payload",
    "projection_url_for_authoring_run",
]
