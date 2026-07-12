from __future__ import annotations

from datetime import datetime
from datetime import timezone
from pathlib import Path
from uuid import UUID

import pytest

from onyx.db.trust_packet_projection import projection_cache_write_from_publish_result
from onyx.skills.trust_packet.github_publisher import GitHubPublishRequest
from onyx.skills.trust_packet.github_publisher import GitHubPublishResult
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import ProjectionCheckStatus

SKILL_SLUG = "refund_eligibility"
SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
ARTIFACT_ROOT = Path("backend/tests/fixtures/trust_packet/refund_eligibility_valid")
TARGET = GitHubRepoTarget(owner="swish", repo="agent-skills")
PR_URL = "https://github.com/swish/agent-skills/pull/17"
HEAD_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
NOW = datetime(2026, 5, 20, 12, 0, tzinfo=timezone.utc)
RUN_ID = UUID("22222222-2222-4222-8222-222222222222")


def _request() -> GitHubPublishRequest:
    return GitHubPublishRequest(
        target=TARGET,
        artifact_root=ARTIFACT_ROOT,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        run_id="00000000-0000-0000-0000-000000000456",
    )


def _result(
    *,
    state: GitHubPublishState,
    pr_url: str | None = PR_URL,
    head_sha: str | None = HEAD_SHA,
) -> GitHubPublishResult:
    return GitHubPublishResult(
        state=state,
        branch_key=(
            "skilllayer/refund_eligibility/"
            "6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
        ),
        pr_url=pr_url,
        head_sha=head_sha,
    )


def test_publish_result_write_marks_new_pr_as_pending_validation() -> None:
    entry = projection_cache_write_from_publish_result(
        _request(),
        _result(state=GitHubPublishState.CREATED),
        generation_run_id=RUN_ID,
        now=NOW,
    )

    assert entry.generation_run_id == RUN_ID
    assert entry.skill_slug == SKILL_SLUG
    assert entry.source_bundle_hash == SOURCE_BUNDLE_HASH
    assert entry.artifact_root == ARTIFACT_ROOT.as_posix()
    assert entry.github_target_owner == TARGET.owner
    assert entry.github_target_repo == TARGET.repo
    assert entry.pr_url == PR_URL
    assert entry.pr_head_sha == HEAD_SHA
    assert entry.validated_head_sha is None
    assert entry.check_status == ProjectionCheckStatus.PENDING
    assert entry.publish_state == GitHubPublishState.CREATED
    assert entry.generation_status == TrustPacketGenerationStatus.SUCCEEDED
    assert entry.last_refreshed_at == NOW
    assert entry.github_unavailable is False


def test_publish_result_write_marks_stale_head_as_stale_check() -> None:
    entry = projection_cache_write_from_publish_result(
        _request(),
        _result(state=GitHubPublishState.STALE_HEAD),
        generation_run_id=RUN_ID,
        now=NOW,
    )

    assert entry.pr_url == PR_URL
    assert entry.pr_head_sha == HEAD_SHA
    assert entry.check_status == ProjectionCheckStatus.STALE
    assert entry.publish_state == GitHubPublishState.STALE_HEAD


def test_publish_result_write_redacts_unsafe_pr_url() -> None:
    entry = projection_cache_write_from_publish_result(
        _request(),
        _result(
            state=GitHubPublishState.PERMISSION_DENIED,
            pr_url="https://github.com/attacker/agent-skills/pull/17",
        ),
        generation_run_id=RUN_ID,
        now=NOW,
    )

    assert entry.pr_url is None
    assert entry.check_status == ProjectionCheckStatus.UNAVAILABLE
    assert entry.publish_state == GitHubPublishState.PERMISSION_DENIED


def test_publish_result_write_tracks_github_unavailable_states() -> None:
    entry = projection_cache_write_from_publish_result(
        _request(),
        _result(state=GitHubPublishState.RATE_LIMITED, pr_url=None, head_sha=None),
        generation_run_id=RUN_ID,
        now=NOW,
    )

    assert entry.check_status == ProjectionCheckStatus.UNAVAILABLE
    assert entry.github_unavailable is True


def test_publish_result_write_marks_publish_not_configured_as_unavailable() -> None:
    entry = projection_cache_write_from_publish_result(
        _request(),
        _result(
            state=GitHubPublishState.PUBLISH_NOT_CONFIGURED,
            pr_url=None,
            head_sha=None,
        ),
        generation_run_id=RUN_ID,
        now=NOW,
    )

    assert entry.pr_url is None
    assert entry.pr_head_sha is None
    assert entry.check_status == ProjectionCheckStatus.UNAVAILABLE
    assert entry.publish_state == GitHubPublishState.PUBLISH_NOT_CONFIGURED
    assert entry.github_unavailable is True


def test_publish_result_write_rejects_naive_now() -> None:
    with pytest.raises(ValueError, match="now must be timezone-aware"):
        projection_cache_write_from_publish_result(
            _request(),
            _result(state=GitHubPublishState.CREATED),
            generation_run_id=RUN_ID,
            now=datetime(2026, 5, 20, 12, 0),
        )
