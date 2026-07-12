from __future__ import annotations

import json
import shutil
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path
from uuid import UUID

import pytest

from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import _IGNORED_DIRECTORY_ENTRY_SUFFIXES
from onyx.skills.trust_packet.projection import build_lifecycle_projection
from onyx.skills.trust_packet.projection import build_trust_packet_projection
from onyx.skills.trust_packet.projection import projection_to_index_item
from onyx.skills.trust_packet.projection import projection_with_reviewed_import_gate
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.projection import ProjectionFreshnessStatus
from onyx.skills.trust_packet.projection import RUNTIME_LOCK_COPY
from onyx.skills.trust_packet.projection import TrustPacketLifecycleProjectionInput
from onyx.skills.trust_packet.projection import TrustPacketProjectionInput
from onyx.skills.trust_packet.status import ReadinessStatus
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

FIXTURE_ROOT = Path("backend/tests/fixtures/trust_packet/refund_eligibility_valid")
_CODEGEN_MANIFEST = {
    "manifest_version": "capability_manifest.v1",
    "runtime": "payments",
    "entrypoint": "scripts/refund.py",
    "description": "Issue a TEST-mode Razorpay refund.",
    "action": "razorpay.refund.create",
    "reversible": True,
    "allowed_hosts": ["api.razorpay.com"],
    "allowed_endpoints": ["POST /v1/payments/{payment_id}/refund"],
    "required_env_vars": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"],
    "required_scopes": [],
}
NOW = datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc)
TARGET = GitHubRepoTarget(owner="swish", repo="agent-skills")
PR_URL = "https://github.com/swish/agent-skills/pull/17"
HEAD_SHA = "abc123"
RUN_ID = UUID("22222222-2222-4222-8222-222222222222")


def _projection_input(**overrides: object) -> TrustPacketProjectionInput:
    payload: dict[str, object] = {
        "artifact_root": FIXTURE_ROOT,
        "target": TARGET,
        "pr_url": PR_URL,
        "pr_head_sha": HEAD_SHA,
        "validated_head_sha": HEAD_SHA,
        "check_status": ProjectionCheckStatus.PASSED,
        "publish_state": GitHubPublishState.UPDATED,
        "generation_status": TrustPacketGenerationStatus.SUCCEEDED,
        "generation_run_id": RUN_ID,
        "last_refreshed_at": NOW,
        "now": NOW,
        "cache_ttl_seconds": 300,
    }
    payload.update(overrides)
    return TrustPacketProjectionInput.model_validate(payload)


def test_ready_projection_requires_exact_fresh_green_pr_state() -> None:
    projection = build_trust_packet_projection(_projection_input())

    assert projection.projection_kind == "artifact"
    assert projection.run_id == RUN_ID
    assert (
        projection.skill_description
        == "Decide whether a Swish customer is eligible, ineligible, or needs "
        "escalation for a refund request."
    )
    assert tuple(entry.path for entry in projection.directory_entries) == (
        "REVIEW.md",
        "SKILL.md",
        "approved_sources.json",
        "edge_cases.md",
        "runtimes",
        "runtimes/elevenlabs.md",
        "scripts",
        "scripts/manifest.json",
        "scripts/skill.py",
        "sources.json",
        "tests",
        "tests/test_refund_eligibility.py",
        "trust_packet.json",
    )
    assert projection.readiness == ReadinessStatus.READY
    assert projection.is_ready is True
    assert projection.ui_copy == "Trust packet is ready for review"
    assert projection.ready_blockers == ()
    assert projection.runtime_locked is True
    assert (
        projection.runtime_lock_copy
        == "ElevenLabs import/use remains locked until reviewed/import verification passes."
    )
    assert projection.pr.url == PR_URL
    assert projection.pr.is_safe_url is True
    assert (
        projection.pr.skill_directory_url
        == "https://github.com/swish/agent-skills/tree/main/refund_eligibility"
    )
    assert projection.pr.head_sha == HEAD_SHA
    assert projection.pr.validated_head_sha == HEAD_SHA
    assert projection.pr.check_status == ProjectionCheckStatus.PASSED
    assert projection.pr.publish_state == GitHubPublishState.UPDATED
    assert projection.freshness.status == ProjectionFreshnessStatus.FRESH
    assert projection.freshness.last_refreshed_at == NOW
    assert projection.freshness.stale_after == NOW + timedelta(seconds=300)
    assert projection.freshness.etag.startswith("sha256:")
    assert projection.approved_source_count == 1
    assert projection.claim_count == 6
    assert projection.test_count == 7
    assert projection.blocker_count == 0
    assert projection.runtime_profiles == ("elevenlabs",)
    expected_test_counts_by_claim = {
        "claim_refund_window": 4,
        "claim_eligible_reasons": 3,
        "claim_refund_exclusions": 2,
        "claim_request_information": 1,
        "claim_review_timeline": 1,
        "claim_approved_refund_processing": 1,
    }
    assert len(projection.claim_evidence_test_rows) == 6
    assert tuple(row.claim_id for row in projection.claim_evidence_test_rows) == tuple(
        expected_test_counts_by_claim
    )
    for row in projection.claim_evidence_test_rows:
        assert row.claim_id
        assert row.claim_text
        assert row.evidence_count == 1
        assert row.test_count == expected_test_counts_by_claim[row.claim_id]
        assert row.blocker_count == 0
        assert row.status == ReadinessStatus.READY
        assert row.blocker_messages == ()

    index_item = projection_to_index_item(projection)
    assert index_item.skill_slug == "refund_eligibility"
    assert index_item.readiness == ReadinessStatus.READY
    assert index_item.pr_url == PR_URL
    assert index_item.last_refreshed_at == NOW
    assert index_item.stale_after == NOW + timedelta(seconds=300)
    assert index_item.blocker_count == 0
    assert index_item.ui_copy == "Trust packet is ready for review"


def test_lifecycle_projection_represents_queued_run_without_artifacts() -> None:
    projection = build_lifecycle_projection(
        TrustPacketLifecycleProjectionInput(
            skill_slug="send_discount_offer",
            source_bundle_hash="sha256:" + "8" * 64,
            generation_run_id=RUN_ID,
            generation_status=TrustPacketGenerationStatus.QUEUED,
            terminal_error_code=None,
            terminal_error_message=None,
            last_refreshed_at=NOW,
            now=NOW,
            cache_ttl_seconds=300,
        )
    )

    assert projection.projection_kind == "lifecycle"
    assert projection.skill_slug == "send_discount_offer"
    assert projection.run_id == RUN_ID
    assert projection.readiness == ReadinessStatus.GENERATION_IN_PROGRESS
    assert projection.is_ready is False
    assert projection.runtime_locked is True
    assert projection.pr_url is None
    assert projection.ui_copy == "Draft generation is queued"
    assert projection.runtime_lock_copy == RUNTIME_LOCK_COPY


def test_full_projection_keeps_runtime_locked_even_when_review_ready() -> None:
    projection = build_trust_packet_projection(
        _projection_input(
            generation_run_id=RUN_ID,
            target=GitHubRepoTarget(owner="swish", repo="agent-skills"),
        )
    )

    assert projection.projection_kind == "artifact"
    assert projection.run_id == RUN_ID
    assert projection.readiness == ReadinessStatus.READY
    assert projection.is_ready is True
    assert projection.runtime_locked is True
    assert "ElevenLabs import/use remains locked" in projection.runtime_lock_copy


def test_runtime_lock_copy_uses_runtime_profile_subject(tmp_path: Path) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["runtime_profiles"][0]["runtime"] = "whatsapp"
    packet["runtime_profiles"][0]["profile_path"] = "runtimes/whatsapp.md"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")
    (artifact_root / "runtimes" / "whatsapp.md").write_text(
        "WhatsApp runtime profile.\n",
        encoding="utf-8",
    )

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert (
        projection.runtime_lock_copy
        == "WhatsApp import/use remains locked until reviewed/import "
        "verification passes."
    )


def test_projection_ignores_generated_cache_files_and_bad_skill_frontmatter(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    (artifact_root / "SKILL.md").write_text(
        "---\ndescription: [not, a, string]\n---\n# Refund eligibility\n",
        encoding="utf-8",
    )
    cache_dir = artifact_root / "tests" / "__pycache__"
    cache_dir.mkdir(exist_ok=True)
    (cache_dir / "test_refund_eligibility.cpython-311.pyc").write_bytes(b"cache")

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )
    paths = {entry.path for entry in projection.directory_entries}

    assert projection.skill_description is None
    assert "tests/__pycache__" not in paths
    assert "tests/__pycache__/test_refund_eligibility.cpython-311.pyc" not in paths
    assert "tests/test_refund_eligibility.py" in paths


def test_merged_exact_head_success_stays_ready_and_runtime_locked() -> None:
    projection = build_trust_packet_projection(
        _projection_input(publish_state=GitHubPublishState.PR_MERGED)
    )

    assert projection.readiness == ReadinessStatus.READY
    assert projection.is_ready is True
    assert projection.ui_copy == "Trust packet is ready for review"
    assert projection.ready_blockers == ()
    assert projection.pr.publish_state == GitHubPublishState.PR_MERGED
    assert projection.runtime_locked is True


def test_projection_defaults_runtime_import_ineligible_until_gate_exists() -> None:
    projection = build_trust_packet_projection(_projection_input())

    assert projection.runtime_locked is True
    assert projection.runtime_import_eligible is False
    assert projection.runtime_gate_id is None
    assert (
        "remains locked until reviewed/import verification passes"
        in projection.runtime_lock_copy
    )


def test_projection_can_overlay_reviewed_import_gate() -> None:
    projection = build_trust_packet_projection(_projection_input())
    gate_id = UUID("33333333-3333-4333-8333-333333333333")

    eligible = projection_with_reviewed_import_gate(
        projection,
        runtime_gate_id=gate_id,
    )

    assert eligible.runtime_locked is False
    assert eligible.runtime_import_eligible is True
    assert eligible.runtime_gate_id == gate_id
    assert "reviewed/import verification passed" in eligible.runtime_lock_copy.lower()
    assert eligible.freshness.etag.startswith("sha256:")
    assert eligible.freshness.etag != projection.freshness.etag


def test_unsafe_pr_url_blocks_ready() -> None:
    projection = build_trust_packet_projection(
        _projection_input(pr_url="https://evil.example/swish/agent-skills/pull/17")
    )

    assert projection.readiness == ReadinessStatus.BLOCKED
    assert projection.is_ready is False
    assert projection.ui_copy == "safe GitHub PR URL is missing"
    assert projection.pr.url is None
    assert projection.pr.is_safe_url is False
    assert "safe GitHub PR URL is missing" in projection.ready_blockers
    assert projection.blocker_count == len(projection.ready_blockers)
    assert projection.blocker_count > 0

    index_item = projection_to_index_item(projection)
    assert index_item.blocker_count == projection.blocker_count


def test_validated_head_mismatch_is_stale() -> None:
    projection = build_trust_packet_projection(
        _projection_input(validated_head_sha="different")
    )

    assert projection.readiness == ReadinessStatus.STALE
    assert projection.is_ready is False
    assert projection.ui_copy == "GitHub validation is stale for the current PR head"
    assert (
        "GitHub validation is stale for the current PR head"
        in projection.ready_blockers
    )


def test_failed_github_check_is_validation_failed() -> None:
    projection = build_trust_packet_projection(
        _projection_input(check_status=ProjectionCheckStatus.FAILED)
    )

    assert projection.readiness == ReadinessStatus.VALIDATION_FAILED
    assert projection.is_ready is False
    assert projection.ui_copy == "GitHub exact-head validation failed"
    assert "GitHub exact-head validation failed" in projection.ready_blockers


def test_generation_running_blocks_ready() -> None:
    projection = build_trust_packet_projection(
        _projection_input(generation_status=TrustPacketGenerationStatus.RUNNING)
    )

    assert projection.readiness == ReadinessStatus.GENERATION_IN_PROGRESS
    assert projection.is_ready is False
    assert projection.ui_copy == "Draft generation is still in progress"
    assert "Draft generation is still in progress" in projection.ready_blockers


def test_missing_generation_status_is_draft_and_blocks_ready() -> None:
    projection = build_trust_packet_projection(
        _projection_input(generation_status=None)
    )

    assert projection.readiness == ReadinessStatus.DRAFT
    assert projection.is_ready is False
    assert projection.ui_copy == "Draft generation has not succeeded"
    assert "Draft generation has not succeeded" in projection.ready_blockers


def test_permission_denied_takes_precedence_but_freshness_still_reports_stale() -> None:
    projection = build_trust_packet_projection(
        _projection_input(
            publish_state=GitHubPublishState.PERMISSION_DENIED,
            validated_head_sha="different",
            check_status=ProjectionCheckStatus.FAILED,
            last_refreshed_at=NOW - timedelta(seconds=301),
        )
    )

    assert projection.readiness == ReadinessStatus.PERMISSION_DENIED
    assert projection.is_ready is False
    assert projection.ui_copy == "GitHub permission is denied"
    assert projection.freshness.status == ProjectionFreshnessStatus.STALE
    assert projection.freshness.stale_after == NOW - timedelta(seconds=1)


def test_ui_copy_follows_readiness_precedence_over_blocker_order() -> None:
    projection = build_trust_packet_projection(
        _projection_input(
            check_status=ProjectionCheckStatus.FAILED,
            publish_state=GitHubPublishState.STALE_HEAD,
        )
    )

    assert projection.readiness == ReadinessStatus.VALIDATION_FAILED
    assert projection.is_ready is False
    assert projection.ui_copy == "GitHub exact-head validation failed"
    assert "GitHub PR head is stale" in projection.ready_blockers
    assert "GitHub exact-head validation failed" in projection.ready_blockers


@pytest.mark.parametrize(
    ("publish_state", "expected_status", "expected_message"),
    [
        (
            GitHubPublishState.STALE_HEAD,
            ReadinessStatus.STALE,
            "GitHub PR head is stale",
        ),
        (
            GitHubPublishState.LOCKED,
            ReadinessStatus.BLOCKED,
            "GitHub publish is locked",
        ),
        (
            GitHubPublishState.UNSAFE_PR_URL,
            ReadinessStatus.BLOCKED,
            "safe GitHub PR URL is missing",
        ),
        (
            GitHubPublishState.PERMISSION_DENIED,
            ReadinessStatus.PERMISSION_DENIED,
            "GitHub permission is denied",
        ),
        (
            GitHubPublishState.APP_UNINSTALLED,
            ReadinessStatus.PERMISSION_DENIED,
            "GitHub app is uninstalled",
        ),
        (
            GitHubPublishState.ACTIONS_DISABLED,
            ReadinessStatus.BLOCKED,
            "GitHub Actions are disabled",
        ),
        (
            GitHubPublishState.RATE_LIMITED,
            ReadinessStatus.BLOCKED,
            "GitHub rate limit is blocking projection",
        ),
        (
            GitHubPublishState.PR_CLOSED,
            ReadinessStatus.BLOCKED,
            "GitHub PR is closed",
        ),
        (
            GitHubPublishState.BRANCH_DELETED,
            ReadinessStatus.BLOCKED,
            "GitHub PR branch was deleted",
        ),
        (
            GitHubPublishState.REPO_MOVED,
            ReadinessStatus.BLOCKED,
            "GitHub repository moved",
        ),
        (
            GitHubPublishState.PR_INACCESSIBLE,
            ReadinessStatus.BLOCKED,
            "GitHub PR is inaccessible",
        ),
        (
            GitHubPublishState.CHECK_STALE,
            ReadinessStatus.STALE,
            "GitHub exact-head validation is stale",
        ),
    ],
)
def test_unsafe_github_publish_states_never_return_ready(
    publish_state: GitHubPublishState,
    expected_status: ReadinessStatus,
    expected_message: str,
) -> None:
    projection = build_trust_packet_projection(
        _projection_input(publish_state=publish_state)
    )

    assert projection.readiness == expected_status
    assert projection.readiness != ReadinessStatus.READY
    assert projection.is_ready is False
    assert projection.ui_copy == expected_message
    assert expected_message in projection.ready_blockers


def test_age_stale_cache_stays_ready_when_github_confirmed_green() -> None:
    # Regression: the `/skills` list never refreshes the projection cache, so a
    # merged, GitHub-green skill older than the TTL must NOT read STALE purely
    # from cache age. Age is a re-poll hint, not a readiness signal; the real
    # staleness signals (github-unavailable, head-mismatch, stale check/publish)
    # still gate. Freshness metadata stays STALE so the refresh layer can act.
    projection = build_trust_packet_projection(
        _projection_input(last_refreshed_at=NOW - timedelta(seconds=600))
    )

    assert projection.readiness == ReadinessStatus.READY
    assert projection.is_ready is True
    assert projection.ui_copy == "Trust packet is ready for review"
    assert projection.ready_blockers == ()
    assert "Projection cache is stale" not in projection.ready_blockers
    assert projection.freshness.status == ProjectionFreshnessStatus.STALE
    assert projection.freshness.last_refreshed_at == NOW - timedelta(seconds=600)
    assert projection.freshness.stale_after == NOW - timedelta(seconds=300)


def test_future_cache_timestamp_reports_stale_freshness_and_message() -> None:
    projection = build_trust_packet_projection(
        _projection_input(last_refreshed_at=NOW + timedelta(seconds=1))
    )

    assert projection.readiness == ReadinessStatus.STALE
    assert projection.is_ready is False
    assert projection.ui_copy == "Projection cache timestamp is in the future"
    assert projection.freshness.status == ProjectionFreshnessStatus.STALE
    assert projection.freshness.last_refreshed_at == NOW
    assert projection.freshness.stale_after == NOW
    assert "Projection cache timestamp is in the future" in projection.ready_blockers


def test_github_unavailable_reports_unavailable_freshness_and_stale_readiness() -> None:
    projection = build_trust_packet_projection(
        _projection_input(github_unavailable=True)
    )

    assert projection.readiness == ReadinessStatus.STALE
    assert projection.is_ready is False
    assert projection.ui_copy == "GitHub projection is unavailable"
    assert projection.freshness.status == ProjectionFreshnessStatus.GITHUB_UNAVAILABLE
    assert "GitHub projection is unavailable" in projection.ready_blockers


def test_lowercase_source_conflict_returns_source_conflict(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["review_status"] = "blocked"
    packet["blockers"] = [
        {
            "id": "blocker_source_conflict",
            "code": "source_conflict",
            "message": "Refund exclusions conflict.",
            "owner": "swish",
            "retryable": True,
            "claim_ids": ["claim_refund_exclusions"],
        }
    ]
    for claim in packet["claims"]:
        if claim["id"] == "claim_refund_exclusions":
            claim["blocker_ids"] = ["blocker_source_conflict"]
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.readiness == ReadinessStatus.SOURCE_CONFLICT
    assert projection.is_ready is False
    assert projection.ui_copy == "Approved sources have conflicting evidence"
    assert "Refund exclusions conflict." in projection.ready_blockers
    conflict_rows = [
        row
        for row in projection.claim_evidence_test_rows
        if row.claim_id == "claim_refund_exclusions"
    ]
    assert conflict_rows[0].status == ReadinessStatus.SOURCE_CONFLICT
    assert conflict_rows[0].blocker_count == 1
    assert conflict_rows[0].blocker_messages == ("Refund exclusions conflict.",)


def test_failed_generated_test_returns_validation_failed(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["review_status"] = "validation_failed"
    packet["tests"][0]["status"] = "fail"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.readiness == ReadinessStatus.VALIDATION_FAILED
    assert projection.is_ready is False
    assert projection.ui_copy == "Trust packet tests failed"
    assert "Trust packet tests failed" in projection.ready_blockers
    assert projection.blocker_count == len(projection.ready_blockers)
    failed_rows = [
        row
        for row in projection.claim_evidence_test_rows
        if row.claim_id == "claim_refund_window"
    ]
    assert failed_rows[0].status == ReadinessStatus.VALIDATION_FAILED
    assert failed_rows[0].blocker_count == 1
    assert failed_rows[0].blocker_messages == ("Trust packet tests failed",)


def test_missing_generated_test_coverage_returns_validation_failed(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    for generated_test in packet["tests"]:
        if generated_test["id"] == "test_missing_required_information":
            generated_test["claim_ids"] = ["claim_review_timeline"]
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.test_count == 7
    assert projection.readiness == ReadinessStatus.VALIDATION_FAILED
    assert projection.is_ready is False
    assert projection.ui_copy == "Trust packet test coverage is missing"
    assert "Trust packet test coverage is missing" in projection.ready_blockers
    missing_test_rows = [
        row
        for row in projection.claim_evidence_test_rows
        if row.claim_id == "claim_request_information"
    ]
    assert missing_test_rows[0].test_count == 0
    assert missing_test_rows[0].status == ReadinessStatus.VALIDATION_FAILED
    assert missing_test_rows[0].blocker_count == 1
    assert missing_test_rows[0].blocker_messages == (
        "Trust packet test coverage is missing",
    )


def test_needs_source_generated_test_marks_claim_row_needs_source(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["review_status"] = "blocked"
    packet["tests"][0]["status"] = "needs_source"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.readiness == ReadinessStatus.NEEDS_SOURCE
    assert projection.is_ready is False
    assert projection.ui_copy == "Approved evidence is missing"
    assert "Approved evidence is missing" in projection.ready_blockers
    needs_source_rows = [
        row
        for row in projection.claim_evidence_test_rows
        if row.claim_id == "claim_refund_window"
    ]
    assert needs_source_rows[0].status == ReadinessStatus.NEEDS_SOURCE
    assert needs_source_rows[0].blocker_count == 1
    assert needs_source_rows[0].blocker_messages == ("Trust packet test needs source",)


def test_etag_changes_when_github_check_state_changes() -> None:
    passed_projection = build_trust_packet_projection(_projection_input())
    pending_projection = build_trust_packet_projection(
        _projection_input(check_status=ProjectionCheckStatus.PENDING)
    )

    assert passed_projection.freshness.etag.startswith("sha256:")
    assert pending_projection.freshness.etag.startswith("sha256:")
    assert passed_projection.freshness.etag != pending_projection.freshness.etag


def test_projection_surfaces_scripts_directory_entries() -> None:
    projection = build_trust_packet_projection(_projection_input())
    paths = {entry.path for entry in projection.directory_entries}
    assert "scripts" in paths
    assert "scripts/skill.py" in paths
    assert "scripts/manifest.json" in paths


def test_projection_surfaces_reviewer_fields_for_codegen_packet(
    tmp_path: Path,
) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    scripts_dir = artifact_root / "scripts"
    (scripts_dir / "refund.py").write_text(
        GOOD_RAZORPAY_REFUND_SCRIPT, encoding="utf-8"
    )
    (scripts_dir / "manifest.json").write_text(
        json.dumps(_CODEGEN_MANIFEST, indent=2, sort_keys=True), encoding="utf-8"
    )

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.scan_verdict is not None
    assert projection.scan_verdict.status == "passed"
    assert projection.egress_summary is not None
    assert projection.egress_summary.allowed_hosts == ("api.razorpay.com",)
    assert projection.script_artifacts[0].path == "scripts/refund.py"
    assert projection.capability_manifest is not None
    assert projection.capability_manifest["action"] == "razorpay.refund.create"


def test_projection_reviewer_fields_empty_for_placeholder() -> None:
    projection = build_trust_packet_projection(_projection_input())

    assert projection.scan_verdict is None
    assert projection.egress_summary is None
    assert projection.script_artifacts == ()
    assert projection.capability_manifest is None
    assert ".py" not in _IGNORED_DIRECTORY_ENTRY_SUFFIXES


def test_flagged_scan_verdict_blocks_readiness(tmp_path: Path) -> None:
    artifact_root = tmp_path / "trust_packet"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    scripts_dir = artifact_root / "scripts"
    (scripts_dir / "refund.py").write_text(
        "import socket\ndef run():\n    socket.socket()\n", encoding="utf-8"
    )
    (scripts_dir / "manifest.json").write_text(
        json.dumps(_CODEGEN_MANIFEST, indent=2, sort_keys=True), encoding="utf-8"
    )

    projection = build_trust_packet_projection(
        _projection_input(artifact_root=artifact_root)
    )

    assert projection.scan_verdict is not None
    assert projection.scan_verdict.status == "flagged"
    assert projection.readiness != ReadinessStatus.READY
    assert any("scan" in b.lower() for b in projection.ready_blockers)
