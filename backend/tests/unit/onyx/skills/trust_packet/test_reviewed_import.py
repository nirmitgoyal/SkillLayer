from __future__ import annotations

import json
import shutil
from datetime import datetime
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringGenerationPayload,
)
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import V2_AUTHORING_GITHUB_TARGET
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.pilot_outcome import PilotGithubMergeState
from onyx.skills.trust_packet.pilot_outcome import PilotReviewerDecision
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.reviewed_import import (
    build_reviewed_import_outcome_from_server_evidence,
)
from onyx.skills.trust_packet.reviewed_import import ReviewedImportCandidate
from onyx.skills.trust_packet.reviewed_import import ReviewedImportGitHubEvidence
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry

RUN_ID = UUID("11111111-1111-4111-8111-111111111111")
SOURCE_HASH = "sha256:" + "8" * 64
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
FIXTURE_ROOT = Path("backend/tests/fixtures/trust_packet/refund_eligibility_valid")


@pytest.fixture(autouse=True)
def _stub_github_install_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub the tenant install-row lookup so unit tests don't need a live
    Postgres engine. ``build_reviewed_import_outcome_from_server_evidence``
    now resolves the expected target from the active tenant's GitHub install
    row; these tests assert behaviour against the vendor target projection,
    so we patch both the session opener and ``get_github_install`` in the
    reviewed_import module namespace to return a row whose target equals
    ``V2_AUTHORING_GITHUB_TARGET``."""

    from contextlib import contextmanager
    from typing import Generator

    install_stub = SimpleNamespace(
        target_owner=V2_AUTHORING_GITHUB_TARGET.owner,
        target_repo=V2_AUTHORING_GITHUB_TARGET.repo,
    )

    @contextmanager
    def _fake_session() -> Generator[None, None, None]:
        yield None

    monkeypatch.setattr(
        "onyx.skills.trust_packet.reviewed_import.get_session_with_current_tenant",
        _fake_session,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.reviewed_import.get_github_install",
        lambda _session: install_stub,
    )


def _candidate() -> ReviewedImportCandidate:
    return ReviewedImportCandidate(
        skill_slug="send_discount_offer",
        source_bundle_hash=SOURCE_HASH,
        run_id=RUN_ID,
    )


def _github_evidence(
    *,
    head_sha: str = "a" * 40,
    validated_head_sha: str = "a" * 40,
    runtime_owner_hint: str | None = None,
) -> ReviewedImportGitHubEvidence:
    return ReviewedImportGitHubEvidence(
        target=V2_AUTHORING_GITHUB_TARGET,
        pr_url="https://github.com/parthgupta812/Skills/pull/21",
        head_sha=head_sha,
        validated_head_sha=validated_head_sha,
        check_status=ProjectionCheckStatus.PASSED,
        reviewer_email="techlead@example.com",
        reviewer_decision=PilotReviewerDecision.MERGED,
        github_merge_state=PilotGithubMergeState.MERGED,
        runtime_owner_hint=runtime_owner_hint,
    )


def _source_snapshot() -> ApprovedSourceSnapshot:
    entry = ApprovedSourceSnapshotEntry(
        source_id="slack:C123MARKETING:1716400000.000100",
        source_type=SourceType.SLACK,
        document_id="slack://T123/C123MARKETING/1716400000.000100",
        chunk_version="1716400000.000100",
        content_hash="sha256:" + "1" * 64,
        acl_snapshot=("channel:C123MARKETING",),
        allowed_data_points=("discount details",),
        approved_excerpt="Campaign targets loyalty members in India during May.",
        approved_excerpt_hash="sha256:" + "2" * 64,
        approved_by="source-approver@example.com",
        approved_at=NOW.isoformat(),
        source_metadata={"disclosure_status": "allow"},
    )
    return ApprovedSourceSnapshot.model_construct(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at=NOW.isoformat(),
        entries=(entry,),
        snapshot_hash=SOURCE_HASH,
    )


def _payload(
    *,
    artifact_root: Path,
    runtime_owner: str = "runtime-owner@example.com",
) -> dict[str, object]:
    return {
        "artifact_version": "trust_packet.v1",
        "skill_slug": "send_discount_offer",
        "source_bundle_hash": SOURCE_HASH,
        "structure_reference_slug": "refund_eligibility",
        "runtime_profile": "whatsapp",
        "roles": {
            "source_approver": "source-approver@example.com",
            "business_approver": "business-approver@example.com",
            "technical_reviewer": "techlead@example.com",
            "runtime_owner": runtime_owner,
        },
        "required_customer_fields": ["customer_id", "market", "whatsapp_consent"],
        "deterministic_tests": [
            {
                "id": "eligible",
                "name": "eligible",
                "expected_behavior": "eligible",
                "summary": "campaign applies",
            },
            {
                "id": "ineligible",
                "name": "ineligible",
                "expected_behavior": "ineligible",
                "summary": "campaign expired",
            },
            {
                "id": "escalate",
                "name": "escalate",
                "expected_behavior": "needs_escalation",
                "summary": "source conflict",
            },
            {
                "id": "duplicate",
                "name": "duplicate",
                "expected_behavior": "ineligible",
                "summary": "duplicate offer",
            },
            {
                "id": "missing-consent",
                "name": "missing consent",
                "expected_behavior": "needs_escalation",
                "summary": "consent missing",
            },
        ],
        "publish_intent": "draft_pr_review",
        "artifact_root": artifact_root.as_posix(),
        "publish_target": {"owner": "parthgupta812", "repo": "Skills"},
        "expected_head_sha": None,
    }


def _generation_run(
    *,
    payload: dict[str, object],
    artifact_root: Path,
) -> SimpleNamespace:
    TrustPacketAuthoringGenerationPayload.model_validate(payload)
    return SimpleNamespace(
        id=RUN_ID,
        skill_slug="send_discount_offer",
        source_bundle_hash=SOURCE_HASH,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        request_payload=payload,
        artifact_root=artifact_root.as_posix(),
    )


def _projection_row(
    artifact_root: Path,
    *,
    pr_head_sha: str = "a" * 40,
    validated_head_sha: str = "a" * 40,
) -> SimpleNamespace:
    return SimpleNamespace(
        generation_run_id=RUN_ID,
        skill_slug="send_discount_offer",
        source_bundle_hash=SOURCE_HASH,
        artifact_root=artifact_root.as_posix(),
        github_target_owner="parthgupta812",
        github_target_repo="Skills",
        pr_url="https://github.com/parthgupta812/Skills/pull/21",
        pr_head_sha=pr_head_sha,
        validated_head_sha=validated_head_sha,
        check_status=ProjectionCheckStatus.PASSED.value,
        publish_state=GitHubPublishState.UPDATED.value,
        generation_status=TrustPacketGenerationStatus.SUCCEEDED.value,
    )


def _send_discount_artifacts(tmp_path: Path) -> Path:
    artifact_root = tmp_path / "send_discount_offer"
    shutil.copytree(FIXTURE_ROOT, artifact_root)

    trust_packet_path = artifact_root / "trust_packet.json"
    trust_packet = json.loads(trust_packet_path.read_text(encoding="utf-8"))
    trust_packet["skill_slug"] = "send_discount_offer"
    trust_packet["source_bundle_hash"] = SOURCE_HASH
    trust_packet["blockers"] = []
    trust_packet["runtime_profiles"] = [
        {
            "runtime": "whatsapp",
            "profile_path": "runtimes/whatsapp.md",
            "install_instructions": (
                "Do not install until reviewed/import verification passes."
            ),
            "test_instructions": (
                "Run deterministic customer cases outside skiLLayer."
            ),
            "owner": "runtime-owner@example.com",
        }
    ]
    trust_packet_path.write_text(
        json.dumps(trust_packet, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    runtimes_root = artifact_root / "runtimes"
    (runtimes_root / "elevenlabs.md").unlink()
    (runtimes_root / "whatsapp.md").write_text(
        (
            "WhatsApp runtime profile. Import/use remains blocked until "
            "reviewed/import verification passes.\n"
        ),
        encoding="utf-8",
    )

    # The copied fixture ships scripts/manifest.json pinned to the elevenlabs
    # runtime; realign it with the mutated whatsapp profile so the validator's
    # manifest.runtime-in-profiles cross-check still passes.
    manifest_path = artifact_root / "scripts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["runtime"] = "whatsapp"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return artifact_root


def test_reviewed_import_builds_whatsapp_outcome_from_server_evidence(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)

    outcome = build_reviewed_import_outcome_from_server_evidence(
        candidate=_candidate(),
        source_snapshot=_source_snapshot(),
        generation_run=_generation_run(payload=payload, artifact_root=artifact_root),
        projection_row=_projection_row(artifact_root),
        github_evidence=_github_evidence(),
    )

    assert outcome.skill_slug == "send_discount_offer"
    assert outcome.source_bundle_hash == SOURCE_HASH
    assert outcome.pr_url == "https://github.com/parthgupta812/Skills/pull/21"
    assert outcome.pr_head_sha == "a" * 40
    assert outcome.validated_head_sha == "a" * 40
    assert outcome.check_status == ProjectionCheckStatus.PASSED
    assert outcome.reviewer_email == "techlead@example.com"
    assert outcome.reviewer_decision == PilotReviewerDecision.MERGED
    assert outcome.github_merge_state == PilotGithubMergeState.MERGED
    assert outcome.blocker_state == "none"
    assert outcome.runtime_profile == "whatsapp"
    assert outcome.runtime_test_status == "passed"
    assert outcome.runtime_test_owner == "runtime-owner@example.com"
    assert "Server verified" in outcome.runtime_test_notes


def test_reviewed_import_rejects_forged_runtime_owner_when_payload_disagrees(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(
        artifact_root=artifact_root,
        runtime_owner="trusted-owner@example.com",
    )

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=_generation_run(
                payload=payload, artifact_root=artifact_root
            ),
            projection_row=_projection_row(artifact_root),
            github_evidence=_github_evidence(
                runtime_owner_hint="forged@example.com",
            ),
        )


def test_reviewed_import_rejects_stale_projection_head(tmp_path: Path) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=_generation_run(
                payload=payload, artifact_root=artifact_root
            ),
            projection_row=_projection_row(
                artifact_root=artifact_root,
                pr_head_sha="a" * 40,
                validated_head_sha="b" * 40,
            ),
            github_evidence=_github_evidence(
                head_sha="a" * 40,
                validated_head_sha="b" * 40,
            ),
        )


def test_reviewed_import_rejects_missing_source_snapshot(tmp_path: Path) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=None,
            generation_run=_generation_run(
                payload=payload, artifact_root=artifact_root
            ),
            projection_row=_projection_row(artifact_root),
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_projection_row(tmp_path: Path) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=_generation_run(
                payload=payload, artifact_root=artifact_root
            ),
            projection_row=None,
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_generation_request_payload(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    generation_run = _generation_run(
        payload=_payload(artifact_root=artifact_root),
        artifact_root=artifact_root,
    )
    del generation_run.request_payload

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=generation_run,
            projection_row=_projection_row(artifact_root),
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_generation_artifact_root(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    generation_run = _generation_run(
        payload=_payload(artifact_root=artifact_root),
        artifact_root=artifact_root,
    )
    del generation_run.artifact_root

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=generation_run,
            projection_row=_projection_row(artifact_root),
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_generation_status(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    generation_run = _generation_run(
        payload=_payload(artifact_root=artifact_root),
        artifact_root=artifact_root,
    )
    del generation_run.status

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=generation_run,
            projection_row=_projection_row(artifact_root),
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_publish_state(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)
    projection_row = _projection_row(artifact_root)
    del projection_row.publish_state

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=_generation_run(
                payload=payload,
                artifact_root=artifact_root,
            ),
            projection_row=projection_row,
            github_evidence=_github_evidence(),
        )


def test_reviewed_import_rejects_missing_projection_target(
    tmp_path: Path,
) -> None:
    artifact_root = _send_discount_artifacts(tmp_path)
    payload = _payload(artifact_root=artifact_root)
    projection_row = _projection_row(artifact_root)
    del projection_row.github_target_owner

    with pytest.raises(OnyxError, match="TP_REVIEWED_IMPORT_BLOCKED"):
        build_reviewed_import_outcome_from_server_evidence(
            candidate=_candidate(),
            source_snapshot=_source_snapshot(),
            generation_run=_generation_run(
                payload=payload,
                artifact_root=artifact_root,
            ),
            projection_row=projection_row,
            github_evidence=_github_evidence(),
        )
