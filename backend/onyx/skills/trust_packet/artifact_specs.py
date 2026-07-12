"""Strict typed inputs for draft trust-packet artifact rendering."""

from __future__ import annotations

from typing import Any
from typing import Literal
from typing import Mapping
from typing import Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator

from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot

_HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"


class DraftArtifactInputBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        copied = super().model_copy(update=update, deep=deep)
        if update is None:
            return copied
        return self.__class__.model_validate(copied.model_dump(mode="python"))


class DraftPolicyClaimInput(DraftArtifactInputBase):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence_ids: tuple[str, ...]
    blocker_ids: tuple[str, ...] = ()


class DraftEvidenceInput(DraftArtifactInputBase):
    id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    claim_ids: tuple[str, ...] = Field(min_length=1)
    retrieval_snippet: str = Field(min_length=1)
    synced_at: str = Field(min_length=1)
    content_hash: str = Field(pattern=_HASH_PATTERN)


class DraftPilotCaseInput(DraftArtifactInputBase):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    expected_behavior: str = Field(min_length=1)
    claim_ids: tuple[str, ...] = Field(min_length=1)
    evidence_ids: tuple[str, ...]


class DraftReviewBlockerInput(DraftArtifactInputBase):
    id: str = Field(min_length=1)
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    retryable: bool
    claim_ids: tuple[str, ...] = ()


class DraftSkillBehaviorSpec(DraftArtifactInputBase):
    summary: str = Field(min_length=1)
    decision_rules: tuple[str, ...] = Field(min_length=1)
    escalation_notes: tuple[str, ...] = Field(min_length=1)
    required_fields: tuple[str, ...] = ()


class DraftRuntimeProfileSpec(DraftArtifactInputBase):
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    owner: str = Field(min_length=1)
    install_instructions: str = Field(min_length=1)
    test_instructions: str = Field(min_length=1)
    guidance_lines: tuple[str, ...] = Field(min_length=1)


class DraftSkillScriptSpec(DraftArtifactInputBase):
    path: str = Field(pattern=r"^scripts/[a-z0-9][a-z0-9_-]*\.py$")
    content: str = Field(min_length=1)
    language: Literal["python"] = "python"
    executable: bool = False


class DraftCapabilityManifestSpec(DraftArtifactInputBase):
    manifest_version: Literal["capability_manifest.v1"] = "capability_manifest.v1"
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    entrypoint: str = Field(min_length=1)
    description: str = Field(min_length=1)
    # B2 optional security fields. Defaulted so the Phase-A placeholder path
    # (only runtime/entrypoint/description) keeps validating under extra=forbid.
    allowed_hosts: tuple[str, ...] = ()
    allowed_endpoints: tuple[str, ...] = ()
    required_env_vars: tuple[str, ...] = ()
    required_scopes: tuple[str, ...] = ()
    reversible: bool | None = None
    # Dotted action key reconciled against card.action_key ("razorpay.refund.create").
    action: str | None = Field(default=None, pattern=r"^[a-z0-9]+(\.[a-z0-9_]+){1,3}$")


class DraftReviewCopy(DraftArtifactInputBase):
    summary: str = Field(min_length=1)
    merge_risks: tuple[str, ...] = ()
    reviewer_checklist: tuple[str, ...] = Field(min_length=1)
    runtime_lock: str | None = None
    next_action: str | None = None


class DraftSkillArtifactSpec(DraftArtifactInputBase):
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    structure_reference_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    approved_source_snapshot: ApprovedSourceSnapshot
    generated_at: str = Field(min_length=1)
    behavior: DraftSkillBehaviorSpec
    runtime_profiles: tuple[DraftRuntimeProfileSpec, ...] = Field(min_length=1)
    claims: tuple[DraftPolicyClaimInput, ...] = Field(min_length=1)
    evidence: tuple[DraftEvidenceInput, ...] = Field(min_length=1)
    deterministic_tests: tuple[DraftPilotCaseInput, ...] = Field(min_length=5)
    edge_cases: tuple[str, ...] = ()
    blockers: tuple[DraftReviewBlockerInput, ...] = ()
    review_copy: DraftReviewCopy
    scripts: tuple[DraftSkillScriptSpec, ...] = ()
    capability_manifest: DraftCapabilityManifestSpec | None = None

    @model_validator(mode="after")
    def _validate_spec(self) -> Self:
        if self.approved_source_snapshot.skill_slug != self.skill_slug:
            raise ValueError(
                "approved_source_snapshot.skill_slug must match skill_slug"
            )

        runtime_names = [profile.runtime for profile in self.runtime_profiles]
        duplicate_runtime_names = sorted(
            runtime_name
            for runtime_name in set(runtime_names)
            if runtime_names.count(runtime_name) > 1
        )
        if duplicate_runtime_names:
            raise ValueError(f"duplicate runtime profiles {duplicate_runtime_names}")

        script_paths = [script.path for script in self.scripts]
        duplicate_script_paths = sorted(
            path for path in set(script_paths) if script_paths.count(path) > 1
        )
        if duplicate_script_paths:
            raise ValueError(f"duplicate script paths {duplicate_script_paths}")
        if (
            self.capability_manifest is not None
            and self.capability_manifest.entrypoint not in set(script_paths)
        ):
            raise ValueError(
                "capability_manifest.entrypoint must be one of the script paths"
            )

        return self


__all__ = [
    "DraftCapabilityManifestSpec",
    "DraftEvidenceInput",
    "DraftPilotCaseInput",
    "DraftPolicyClaimInput",
    "DraftReviewBlockerInput",
    "DraftReviewCopy",
    "DraftRuntimeProfileSpec",
    "DraftSkillArtifactSpec",
    "DraftSkillBehaviorSpec",
    "DraftSkillScriptSpec",
]
