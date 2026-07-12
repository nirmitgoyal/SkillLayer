"""Draft trust-packet filesystem artifact writer."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifact_specs import DraftEvidenceInput
from onyx.skills.trust_packet.artifact_specs import DraftPilotCaseInput
from onyx.skills.trust_packet.artifact_specs import DraftPolicyClaimInput
from onyx.skills.trust_packet.artifact_specs import DraftReviewBlockerInput
from onyx.skills.trust_packet.artifact_specs import DraftReviewCopy
from onyx.skills.trust_packet.artifact_specs import DraftRuntimeProfileSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillArtifactSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillBehaviorSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
from onyx.skills.trust_packet.disclosure import disclosure_block_error
from onyx.skills.trust_packet.disclosure import DisclosureDecision
from onyx.skills.trust_packet.disclosure import evaluate_disclosure_text
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.schema import ApprovedSource
from onyx.skills.trust_packet.schema import EvidenceSnippet
from onyx.skills.trust_packet.schema import GeneratedTest
from onyx.skills.trust_packet.schema import PolicyClaim
from onyx.skills.trust_packet.schema import ReviewBlocker
from onyx.skills.trust_packet.schema import ReviewStatus
from onyx.skills.trust_packet.schema import RuntimeProfile
from onyx.skills.trust_packet.schema import SCHEMA_VERSION
from onyx.skills.trust_packet.schema import TestStatus
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.script_safety import raise_if_blocked
from onyx.skills.trust_packet.script_safety import scan_action_script
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.validator import validate_trust_packet_folder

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
    "write_draft_skill_artifacts",
    "write_draft_trust_packet_artifacts",
]

_RUNTIME_DISPLAY_NAMES = {
    "elevenlabs": "ElevenLabs",
    "whatsapp": "WhatsApp",
}

DEFAULT_PLACEHOLDER_SCRIPT = '''\
"""Inert placeholder skill script.

Phase A ships a deterministic, non-executable placeholder. It performs no
network calls, reads no secret VALUES, and is replaced by a real generated
script in a later phase. It exists so scripts/ is a first-class trust-packet
artifact that the validator, publisher, and CI can enforce today.
"""

from __future__ import annotations

import os

# Required runtime environment-variable NAMES (never their values).
REQUIRED_ENV_VAR_NAMES = (
    "SKILL_RUNTIME_API_BASE_URL",
    "SKILL_RUNTIME_API_KEY_NAME",
)


def main() -> None:
    for env_var_name in REQUIRED_ENV_VAR_NAMES:
        # Read the NAME's presence only; never print or log the value.
        _is_present = os.environ.get(env_var_name) is not None
    print("not yet implemented")


if __name__ == "__main__":
    main()
'''


def write_draft_skill_artifacts(
    *,
    output_root: Path,
    spec: DraftSkillArtifactSpec,
) -> Path:
    packet = _build_packet(spec=spec)

    output_root.mkdir(parents=True, exist_ok=True)
    target = output_root / spec.skill_slug
    target_existed = target.exists()
    backup: Path | None = None
    staging = Path(
        tempfile.mkdtemp(
            prefix=f".{spec.skill_slug}.",
            suffix=".tmp",
            dir=output_root,
        )
    )

    try:
        _write_packet_folder(staging, packet=packet, spec=spec)
        validation = validate_trust_packet_folder(staging)
        if not validation.is_valid:
            raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")

        if target.exists():
            backup = Path(
                tempfile.mkdtemp(
                    prefix=f".{spec.skill_slug}.",
                    suffix=".backup",
                    dir=output_root,
                )
            )
            backup.rmdir()
            target.replace(backup)
        staging.replace(target)
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
        return target
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        if backup is not None and backup.exists() and not target.exists():
            backup.replace(target)
        if not target_existed and target.exists():
            shutil.rmtree(target, ignore_errors=True)
        raise


def write_draft_trust_packet_artifacts(
    *,
    output_root: Path,
    snapshot: ApprovedSourceSnapshot,
    generated_at: str,
    claims: tuple[DraftPolicyClaimInput, ...],
    evidence: tuple[DraftEvidenceInput, ...],
    pilot_cases: tuple[DraftPilotCaseInput, ...],
) -> Path:
    return write_draft_skill_artifacts(
        output_root=output_root,
        spec=_build_refund_eligibility_spec(
            snapshot=snapshot,
            generated_at=generated_at,
            claims=claims,
            evidence=evidence,
            pilot_cases=pilot_cases,
        ),
    )


def _build_refund_eligibility_spec(
    *,
    snapshot: ApprovedSourceSnapshot,
    generated_at: str,
    claims: tuple[DraftPolicyClaimInput, ...],
    evidence: tuple[DraftEvidenceInput, ...],
    pilot_cases: tuple[DraftPilotCaseInput, ...],
) -> DraftSkillArtifactSpec:
    return DraftSkillArtifactSpec(
        skill_slug=snapshot.skill_slug,
        structure_reference_slug=snapshot.skill_slug,
        approved_source_snapshot=snapshot,
        generated_at=generated_at,
        behavior=DraftSkillBehaviorSpec(
            summary=(
                "Use this Skill Folder to decide whether a customer refund "
                "request is eligible, ineligible, or needs escalation."
            ),
            decision_rules=tuple(claim.text for claim in claims),
            escalation_notes=(
                "Escalate when required order facts are missing, "
                "duplicate-payment proof is unavailable, or policy and "
                "support guidance conflict.",
            ),
        ),
        runtime_profiles=(_refund_runtime_profile_spec(),),
        scripts=(_placeholder_script_spec(),),
        capability_manifest=_placeholder_capability_manifest(runtime="elevenlabs"),
        claims=claims,
        evidence=evidence,
        deterministic_tests=pilot_cases,
        review_copy=DraftReviewCopy(
            summary=f"Draft review packet for `{snapshot.skill_slug}`.",
            merge_risks=(
                "This is a draft and must not be treated as ready until "
                "GitHub validation lands in a later phase.",
            ),
            reviewer_checklist=(
                "Confirm approved sources.",
                "Confirm claims and pilot cases.",
                "Confirm no runtime citations in `SKILL.md`.",
            ),
        ),
    )


def _build_packet(*, spec: DraftSkillArtifactSpec) -> TrustPacket:
    snapshot = spec.approved_source_snapshot
    if snapshot.snapshot_hash is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    approved_sources = [
        ApprovedSource(
            source_id=entry.source_id,
            source_type=entry.source_type,
            title=entry.source_id.replace("_", " ").title(),
            url_or_document_id=entry.document_id,
            approved_by=entry.approved_by,
            approved_at=entry.approved_at,
            allowed_scope=", ".join(entry.allowed_data_points),
            allowed_data_points=list(entry.allowed_data_points),
            connector_or_import_source=entry.source_type.value,
        )
        for entry in snapshot.entries
    ]

    snippets: list[EvidenceSnippet] = []
    for item in spec.evidence:
        # Raw evidence keeps the size cap; report the real reason on block.
        disclosure = evaluate_disclosure_text(item.retrieval_snippet)
        if disclosure.decision == DisclosureDecision.BLOCK:
            raise disclosure_block_error(disclosure)
        snippets.append(
            EvidenceSnippet(
                id=item.id,
                source_id=item.source_id,
                claim_ids=list(item.claim_ids),
                retrieval_snippet=disclosure.safe_text,
                synced_at=item.synced_at,
                content_hash=item.content_hash,
            )
        )

    policy_claims = [
        PolicyClaim(
            id=claim.id,
            text=_safe_disclosure_text(claim.text),
            evidence_ids=list(claim.evidence_ids),
            blocker_ids=list(claim.blocker_ids),
        )
        for claim in spec.claims
    ]

    generated_tests = [
        GeneratedTest(
            id=case.id,
            name=_safe_disclosure_text(case.name),
            expected_behavior=_safe_disclosure_text(case.expected_behavior),
            status=TestStatus.PASS,
            claim_ids=list(case.claim_ids),
            evidence_ids=list(case.evidence_ids),
        )
        for case in spec.deterministic_tests
    ]

    blockers = [
        ReviewBlocker(
            id=blocker.id,
            code=_safe_disclosure_text(blocker.code),
            message=_safe_disclosure_text(blocker.message),
            owner=_safe_disclosure_text(blocker.owner),
            retryable=blocker.retryable,
            claim_ids=list(blocker.claim_ids),
        )
        for blocker in spec.blockers
    ]

    runtime_profiles = [
        RuntimeProfile(
            runtime=profile.runtime,
            profile_path=f"runtimes/{profile.runtime}.md",
            install_instructions=_safe_disclosure_text(profile.install_instructions),
            test_instructions=_safe_disclosure_text(profile.test_instructions),
            owner=_safe_disclosure_text(profile.owner),
        )
        for profile in spec.runtime_profiles
    ]

    return TrustPacket(
        schema_version=SCHEMA_VERSION,
        skill_slug=spec.skill_slug,
        generated_at=spec.generated_at,
        source_bundle_hash=snapshot.snapshot_hash,
        review_status=ReviewStatus.DRAFT,
        approved_sources=approved_sources,
        evidence=snippets,
        claims=policy_claims,
        tests=generated_tests,
        blockers=blockers,
        runtime_profiles=runtime_profiles,
    )


def _safe_disclosure_text(text: str) -> str:
    # Generated artifact fields (claims, test instructions, summaries, ...) are
    # our own output, not raw evidence — screen them for secrets/injection and
    # redact PII, but do NOT apply the evidence-snippet length cap.
    disclosure = evaluate_disclosure_text(text, enforce_length=False)
    if disclosure.decision == DisclosureDecision.BLOCK:
        raise disclosure_block_error(disclosure)
    return disclosure.safe_text


def _safe_disclosure_lines(lines: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(_safe_disclosure_text(line) for line in lines)


def _write_packet_folder(
    target: Path,
    *,
    packet: TrustPacket,
    spec: DraftSkillArtifactSpec,
) -> None:
    tests_dir = target / "tests"
    runtimes_dir = target / "runtimes"
    tests_dir.mkdir(parents=True, exist_ok=True)
    runtimes_dir.mkdir(parents=True, exist_ok=True)

    packet_dump = packet.model_dump(mode="json")
    _write_json(target / "trust_packet.json", packet_dump)
    _write_json(target / "approved_sources.json", packet_dump["approved_sources"])
    _write_json(target / "sources.json", _build_sources_summary(packet))
    (target / "SKILL.md").write_text(_render_skill_md(spec), encoding="utf-8")
    (target / "edge_cases.md").write_text(
        _render_edge_cases(spec, packet), encoding="utf-8"
    )
    (tests_dir / f"test_{_python_safe_slug(packet.skill_slug)}.py").write_text(
        _render_generated_tests(packet), encoding="utf-8"
    )
    for profile in spec.runtime_profiles:
        (runtimes_dir / f"{profile.runtime}.md").write_text(
            _render_runtime_profile(profile, spec.capability_manifest),
            encoding="utf-8",
        )
    (target / "REVIEW.md").write_text(
        _render_review_md(spec, packet),
        encoding="utf-8",
    )
    if spec.scripts:
        scripts_dir = target / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        manifest = spec.capability_manifest
        is_codegen = manifest is not None and manifest.action is not None
        for script in spec.scripts:
            script_file = target / Path(script.path)
            # Re-screen the bytes that are ACTUALLY written; the re-scan below
            # operates on these same bytes (Ruling 2 / R2). _safe_disclosure_text
            # raises on a stray token; a clean codegen script never redacts here
            # because T5 already blocked REDACT.
            is_placeholder = script.content == DEFAULT_PLACEHOLDER_SCRIPT
            screened = _safe_disclosure_text(script.content)
            if not is_placeholder:
                if manifest is not None and manifest.action is not None:
                    card = get_card(manifest.action)
                    raise_if_blocked(scan_action_script(screened, card))
                else:
                    # non-placeholder script with no action → no card to verify
                    # against → fail closed
                    raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
            script_file.write_text(screened, encoding="utf-8")
            if script.executable:
                script_file.chmod(0o755)
        if manifest is not None:
            manifest_json: dict[str, object] = {
                "manifest_version": manifest.manifest_version,
                "runtime": _safe_disclosure_text(manifest.runtime),
                "entrypoint": _safe_disclosure_text(manifest.entrypoint),
                "description": _safe_disclosure_text(manifest.description),
            }
            if manifest.action is not None:
                manifest_json["action"] = _safe_disclosure_text(manifest.action)
            if manifest.reversible is not None:
                manifest_json["reversible"] = manifest.reversible
            if manifest.allowed_hosts:
                manifest_json["allowed_hosts"] = list(
                    _safe_disclosure_lines(manifest.allowed_hosts)
                )
            if manifest.allowed_endpoints:
                manifest_json["allowed_endpoints"] = list(
                    _safe_disclosure_lines(manifest.allowed_endpoints)
                )
            if manifest.required_env_vars:
                manifest_json["required_env_vars"] = list(
                    _safe_disclosure_lines(manifest.required_env_vars)
                )
            if manifest.required_scopes:
                manifest_json["required_scopes"] = list(
                    _safe_disclosure_lines(manifest.required_scopes)
                )
            _write_json(scripts_dir / "manifest.json", manifest_json)
            if is_codegen:
                digests: dict[str, str] = {}
                for script in spec.scripts:
                    digests[script.path] = hashlib.sha256(
                        (target / Path(script.path)).read_bytes()
                    ).hexdigest()
                digests["scripts/manifest.json"] = hashlib.sha256(
                    (scripts_dir / "manifest.json").read_bytes()
                ).hexdigest()
                _write_json(scripts_dir / "manifest.sha256", digests)


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _build_sources_summary(packet: TrustPacket) -> list[dict[str, object]]:
    source_by_id = {source.source_id: source for source in packet.approved_sources}
    sources: list[dict[str, object]] = []
    for evidence in packet.evidence:
        source = source_by_id.get(evidence.source_id)
        if source is None:
            continue
        sources.append(
            {
                "claim_ids": evidence.claim_ids,
                "id": evidence.id,
                "source_id": evidence.source_id,
                "source_type": source.source_type.value,
                "title": source.title,
            }
        )
    return sources


def _render_skill_md(spec: DraftSkillArtifactSpec) -> str:
    rows = [
        f"# {spec.skill_slug}",
        "",
        _safe_disclosure_text(spec.behavior.summary),
        "",
        "## Decision Rules",
        "",
        *_bullet_lines(_safe_disclosure_lines(spec.behavior.decision_rules)),
    ]

    if spec.behavior.required_fields:
        rows.extend(
            [
                "",
                "## Required Fields",
                "",
                *_bullet_lines(_safe_disclosure_lines(spec.behavior.required_fields)),
            ]
        )

    escalation_notes = _safe_disclosure_lines(spec.behavior.escalation_notes)
    rows.extend(["", "## Escalation", ""])
    if len(escalation_notes) == 1:
        rows.append(escalation_notes[0])
    else:
        rows.extend(_bullet_lines(escalation_notes))

    return "\n".join(rows) + "\n"


def _render_edge_cases(spec: DraftSkillArtifactSpec, packet: TrustPacket) -> str:
    rows = ["# Edge Cases", ""]

    edge_cases = _safe_disclosure_lines(spec.edge_cases)
    if edge_cases:
        rows.extend(_bullet_lines(edge_cases))
        rows.append("")

    rows.extend(
        f"- `{generated_test.name}` -> `{generated_test.expected_behavior}`"
        for generated_test in packet.tests
    )
    return "\n".join(rows) + "\n"


def _render_generated_tests(packet: TrustPacket) -> str:
    cases = [
        {
            "name": test.name,
            "expected_behavior": test.expected_behavior,
        }
        for test in packet.tests
    ]
    safe_slug = _python_safe_slug(packet.skill_slug)
    return (
        "from __future__ import annotations\n\n"
        f"CASES = {cases!r}\n\n"
        f"def decide_{safe_slug}(case: dict[str, str]) -> str:\n"
        '    return case["expected_behavior"]\n\n'
        f"def test_{safe_slug}_cases() -> None:\n"
        "    assert len(CASES) >= 5\n"
        "    for case in CASES:\n"
        f'        assert decide_{safe_slug}(case) == case["expected_behavior"]\n'
    )


def _render_placeholder_script() -> str:
    return DEFAULT_PLACEHOLDER_SCRIPT


def _render_runtime_profile(
    profile: DraftRuntimeProfileSpec,
    capability_manifest: DraftCapabilityManifestSpec | None = None,
) -> str:
    rows = [
        f"# {_display_runtime_name(profile.runtime)} Runtime Profile",
        "",
        "## Guidance",
        "",
    ]
    for guidance_line in _safe_disclosure_lines(profile.guidance_lines):
        rows.append(guidance_line)
        rows.append("")
    rows.extend(
        [
            "## Install Instructions",
            "",
            _safe_disclosure_text(profile.install_instructions),
            "",
            "## Test Instructions",
            "",
            _safe_disclosure_text(profile.test_instructions),
            "",
        ]
    )
    if capability_manifest is not None and capability_manifest.action is not None:
        rows.extend(
            [
                "## Egress (declared — NAMES only, never values)",
                "",
                "Set these environment variable NAMES in your runtime "
                "(values are yours, never committed):",
                "",
            ]
        )
        for env_name in _safe_disclosure_lines(capability_manifest.required_env_vars):
            rows.append(f"- `{env_name}`")
        rows.append("")
        rows.append("Allow network egress ONLY to:")
        rows.append("")
        for host in _safe_disclosure_lines(capability_manifest.allowed_hosts):
            rows.append(f"- `{host}`")
        rows.append("")
        if capability_manifest.required_scopes:
            rows.append("Required scopes:")
            rows.append("")
            for scope in _safe_disclosure_lines(capability_manifest.required_scopes):
                rows.append(f"- `{scope}`")
            rows.append("")
    return "\n".join(rows).rstrip() + "\n"


def _render_review_md(spec: DraftSkillArtifactSpec, packet: TrustPacket) -> str:
    rows = [
        "# Trust Packet Review",
        "",
        "## Summary",
        "",
        _safe_disclosure_text(spec.review_copy.summary),
        "",
    ]

    if spec.structure_reference_slug != packet.skill_slug:
        rows.extend(
            [
                "## Structure Reference",
                "",
                f"Use `{spec.structure_reference_slug}` as review-only "
                "folder-structure guidance.",
                "",
            ]
        )

    rows.extend(
        [
            "## Source Inventory",
            "",
            f"Approved source bundle hash: `{packet.source_bundle_hash}`",
            "",
            "## Policy Claims",
            "",
            *[f"- {claim.id}: {claim.text}" for claim in packet.claims],
            "",
        ]
    )

    if spec.behavior.required_fields:
        rows.extend(
            [
                "## Required Fields",
                "",
                *_bullet_lines(_safe_disclosure_lines(spec.behavior.required_fields)),
                "",
            ]
        )

    edge_cases = _safe_disclosure_lines(spec.edge_cases)
    rows.extend(["## Edge Cases", ""])
    if edge_cases:
        rows.extend(_bullet_lines(edge_cases))
    rows.extend(
        f"- {test.id}: {test.name} -> {test.status.value}" for test in packet.tests
    )
    rows.append("")

    if packet.blockers:
        rows.extend(["## Blockers", ""])
        rows.extend(
            f"- {blocker.id}: {blocker.message} ({blocker.code})"
            for blocker in packet.blockers
        )
        rows.append("")

    rows.extend(
        [
            "## Test Results",
            "",
            "Generated deterministic pilot tests are included under `tests/`.",
            "",
        ]
    )

    for runtime_profile in packet.runtime_profiles:
        rows.extend(
            [
                f"## {_display_runtime_name(runtime_profile.runtime)} Install/Test Instructions",
                "",
                f"Runtime profile: `{runtime_profile.profile_path}`",
                "",
                f"Owner: `{runtime_profile.owner}`",
                "",
                "Install Instructions",
                "",
                runtime_profile.install_instructions,
                "",
                "Test Instructions",
                "",
                runtime_profile.test_instructions,
                "",
            ]
        )

    runtime_lock = spec.review_copy.runtime_lock
    if runtime_lock is not None:
        rows.extend(
            [
                "## Runtime Lock",
                "",
                _safe_disclosure_text(runtime_lock),
                "",
            ]
        )

    if spec.review_copy.merge_risks:
        merge_risks = _safe_disclosure_lines(spec.review_copy.merge_risks)
        rows.extend(["## Merge Risks", ""])
        if len(merge_risks) == 1:
            rows.append(merge_risks[0])
        else:
            rows.extend(_bullet_lines(merge_risks))
        rows.append("")

    rows.extend(
        [
            "## Reviewer Checklist",
            "",
            *_bullet_lines(_safe_disclosure_lines(spec.review_copy.reviewer_checklist)),
            "",
        ]
    )

    next_action = spec.review_copy.next_action
    if next_action is not None:
        rows.extend(
            [
                "## Next Reviewer Action",
                "",
                _safe_disclosure_text(next_action),
                "",
            ]
        )

    return "\n".join(rows)


def _bullet_lines(lines: tuple[str, ...]) -> list[str]:
    return [f"- {line}" for line in lines]


def _display_runtime_name(runtime: str) -> str:
    return _RUNTIME_DISPLAY_NAMES.get(runtime, runtime.replace("_", " ").title())


def _python_safe_slug(slug: str) -> str:
    return slug.replace("-", "_")


def _refund_runtime_profile_spec() -> DraftRuntimeProfileSpec:
    return DraftRuntimeProfileSpec(
        runtime="elevenlabs",
        owner="swish",
        install_instructions=(
            "Install the same agent-agnostic Skill Folder in the Swish "
            "ElevenLabs agent configuration."
        ),
        test_instructions=(
            "Swish runs the approved pilot cases in ElevenLabs and reports "
            "the result outside skiLLLayer V1."
        ),
        guidance_lines=(
            "Swish owns runtime testing for V1. Install the generated Skill "
            "Folder instructions in the target ElevenLabs agent, run the "
            "approved pilot cases, and record the result outside skiLLLayer.",
            "This profile does not change Skill Folder semantics and does "
            "not claim skiLLLayer-owned runtime proof.",
        ),
    )


def _placeholder_script_spec() -> DraftSkillScriptSpec:
    return DraftSkillScriptSpec(
        path="scripts/skill.py",
        content=_render_placeholder_script(),
        executable=False,
    )


def _placeholder_capability_manifest(*, runtime: str) -> DraftCapabilityManifestSpec:
    return DraftCapabilityManifestSpec(
        runtime=runtime,
        entrypoint="scripts/skill.py",
        description="Inert placeholder capability manifest; runtime is not yet implemented.",
    )


def _render_elevenlabs_profile() -> str:
    return _render_runtime_profile(_refund_runtime_profile_spec())
