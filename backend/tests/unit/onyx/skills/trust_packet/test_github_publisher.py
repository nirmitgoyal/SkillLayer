from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import cast

import pytest

from onyx.skills.trust_packet import artifacts as trust_packet_artifacts
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.github_publisher import _collect_publishable_paths
from onyx.skills.trust_packet.github_publisher import derive_publish_branch_key
from onyx.skills.trust_packet.github_publisher import GitHubPublishClientError
from onyx.skills.trust_packet.github_publisher import GitHubPublishRequest
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubPullRequest
from onyx.skills.trust_packet.github_publisher import GitHubPullRequestState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.github_publisher import publish_trust_packet
from onyx.skills.trust_packet.github_publisher import V2_AUTHORING_GITHUB_TARGET
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)


def test_branch_key_uses_skill_and_source_bundle_hash() -> None:
    branch = derive_publish_branch_key(
        skill_slug="refund_eligibility",
        source_bundle_hash=(
            "sha256:1111111111111111111111111111111111111111111111111111111111111111"
        ),
    )

    assert branch == (
        "skilllayer/refund_eligibility/"
        "1111111111111111111111111111111111111111111111111111111111111111"
    )


@pytest.mark.parametrize(
    "source_bundle_hash",
    [
        "1111111111111111111111111111111111111111111111111111111111111111",
        "sha256:not-hex",
        "sha256:abc",
    ],
)
def test_branch_key_rejects_invalid_source_bundle_hash(
    source_bundle_hash: str,
) -> None:
    with pytest.raises(ValueError, match="source_bundle_hash"):
        derive_publish_branch_key(
            skill_slug="refund_eligibility",
            source_bundle_hash=source_bundle_hash,
        )


@pytest.mark.parametrize(
    "skill_slug",
    ["RefundEligibility", "refund eligibility", "../refund_eligibility"],
)
def test_branch_key_rejects_invalid_skill_slug(skill_slug: str) -> None:
    with pytest.raises(ValueError, match="skill_slug"):
        derive_publish_branch_key(
            skill_slug=skill_slug,
            source_bundle_hash=(
                "sha256:"
                "1111111111111111111111111111111111111111111111111111111111111111"
            ),
        )


def test_safe_pr_url_accepts_exact_target_repo() -> None:
    target = GitHubRepoTarget(owner="swish", repo="agent-skills")

    assert is_safe_github_pr_url(
        "https://github.com/swish/agent-skills/pull/17",
        target,
    )


def test_v2_authoring_target_is_fixed_to_skills_repo() -> None:
    assert V2_AUTHORING_GITHUB_TARGET.owner == "parthgupta812"
    assert V2_AUTHORING_GITHUB_TARGET.repo == "Skills"
    assert is_safe_github_pr_url(
        "https://github.com/parthgupta812/Skills/pull/17",
        V2_AUTHORING_GITHUB_TARGET,
    )
    assert not is_safe_github_pr_url(
        "https://github.com/parthgupta812/skiLLLayer_onyx/pull/17",
        V2_AUTHORING_GITHUB_TARGET,
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/swish/agent-skills/pull/17",
        "https://github.com/other/agent-skills/pull/17",
        "https://github.com/swish/agent-skills/issues/17",
        "https://evil.example/swish/agent-skills/pull/17",
        "https://github.com/swish/agent-skills/pull/not-a-number",
        "https://github.com/swish/agent-skills/pull/０１",
        "https://github.com/swish/agent-skills/pull/17?redirect=https://evil.example",
        "https://github.com/swish/agent-skills/pull/17#fragment",
    ],
)
def test_safe_pr_url_rejects_unknown_or_unsafe_targets(url: str) -> None:
    target = GitHubRepoTarget(owner="swish", repo="agent-skills")

    assert not is_safe_github_pr_url(url, target)


def test_github_error_catalog_entries_are_complete() -> None:
    required_codes = {
        "TP_GITHUB_PUBLISH_LOCKED",
        "TP_GITHUB_STALE_HEAD",
        "TP_GITHUB_UNSAFE_PR_URL",
        "TP_GITHUB_PERMISSION_DENIED",
        "TP_GITHUB_APP_UNINSTALLED",
        "TP_GITHUB_ACTIONS_DISABLED",
        "TP_GITHUB_RATE_LIMITED",
        "TP_GITHUB_PR_CLOSED",
        "TP_GITHUB_PR_MERGED",
        "TP_GITHUB_BRANCH_DELETED",
        "TP_GITHUB_REPO_MOVED",
        "TP_GITHUB_PR_INACCESSIBLE",
        "TP_GITHUB_CHECK_STALE",
    }

    for code in required_codes:
        spec = get_error_spec(code)
        assert spec.code == code
        assert spec.problem
        assert spec.fix
        assert spec.ui_copy
        assert spec.owner in {"developer", "reviewer", "operator", "swish"}


def test_publish_states_are_projection_ready() -> None:
    assert GitHubPublishState.CREATED.value == "created"
    assert GitHubPublishState.UPDATED.value == "updated"
    assert GitHubPublishState.STALE_HEAD.value == "stale_head"
    assert GitHubPublishState.PERMISSION_DENIED.value == "permission_denied"
    assert GitHubPublishState.ACTIONS_DISABLED.value == "actions_disabled"


FIXTURE_ROOT = (
    Path(__file__).resolve().parents[4]
    / "fixtures"
    / "trust_packet"
    / "refund_eligibility_valid"
)
FIXTURE_SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)


class _MemoryPublishLock:
    def __init__(self, acquired: bool = True) -> None:
        self.acquired = acquired
        self.keys: list[str] = []
        self.released: list[str] = []

    def acquire(self, branch_key: str) -> bool:
        self.keys.append(branch_key)
        return self.acquired

    def release(self, branch_key: str) -> None:
        self.released.append(branch_key)


class _FakeGitHubClient:
    def __init__(
        self,
        existing_pr: GitHubPullRequest | None = None,
        actions_enabled: bool = True,
        failures: dict[str, GitHubPublishClientError] | None = None,
    ) -> None:
        self.existing_pr = existing_pr
        self.actions_enabled = actions_enabled
        self.created_pr_url = "https://github.com/swish/agent-skills/pull/17"
        self.failures = failures or {}
        self.writes: list[dict[str, object]] = []

    def _raise_if_configured(self, operation: str) -> None:
        if operation in self.failures:
            raise self.failures[operation]

    def get_open_pull_request(self, branch_key: str) -> GitHubPullRequest | None:
        assert branch_key
        self._raise_if_configured("get_open_pull_request")
        return self.existing_pr

    def repository_actions_enabled(self) -> bool:
        self._raise_if_configured("repository_actions_enabled")
        return self.actions_enabled

    def upsert_branch_files(
        self,
        *,
        branch_key: str,
        expected_head_sha: str | None,
        files: dict[str, str],
    ) -> str:
        self._raise_if_configured("upsert_branch_files")
        self.writes.append(
            {
                "branch_key": branch_key,
                "expected_head_sha": expected_head_sha,
                "files": files,
            }
        )
        return "published-head-sha"

    def create_draft_pull_request(
        self,
        *,
        branch_key: str,
        title: str,
        body: str,
    ) -> GitHubPullRequest:
        assert branch_key
        assert title
        assert body
        self._raise_if_configured("create_draft_pull_request")
        return GitHubPullRequest(
            number=17,
            url=self.created_pr_url,
            head_sha="published-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        )

    def update_pull_request_body(
        self,
        *,
        number: int,
        body: str,
    ) -> None:
        self._raise_if_configured("update_pull_request_body")
        self.writes.append({"number": number, "body": body})


def _first_published_files(client: _FakeGitHubClient) -> dict[str, str]:
    files = client.writes[0]["files"]
    assert isinstance(files, dict)
    return cast(dict[str, str], files)


def _copy_fixture(tmp_path: Path) -> Path:
    artifact_root = tmp_path / "refund_eligibility_valid"
    shutil.copytree(
        FIXTURE_ROOT,
        artifact_root,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    return artifact_root


def _request(
    *,
    artifact_root: Path = FIXTURE_ROOT,
    skill_slug: str = "refund_eligibility",
    source_bundle_hash: str = FIXTURE_SOURCE_BUNDLE_HASH,
    expected_head_sha: str | None = None,
) -> GitHubPublishRequest:
    return GitHubPublishRequest(
        target=GitHubRepoTarget(owner="swish", repo="agent-skills"),
        artifact_root=artifact_root,
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        run_id="00000000-0000-0000-0000-000000000456",
        expected_head_sha=expected_head_sha,
    )


def test_publish_creates_draft_pr_when_no_open_pr_exists() -> None:
    client = _FakeGitHubClient()
    lock = _MemoryPublishLock()

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=lock,
    )

    assert result.state == GitHubPublishState.CREATED
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/17"
    assert result.head_sha == "published-head-sha"
    assert lock.keys == [result.branch_key]
    assert lock.released == [result.branch_key]
    files = _first_published_files(client)
    assert ".github/workflows/skilllayer-trust-packet-validate.yml" in files
    assert "refund_eligibility/trust_packet.json" in files
    assert "refund_eligibility/scripts/skill.py" in files
    assert "refund_eligibility/scripts/manifest.json" in files


def test_publish_updates_existing_pr_when_expected_head_matches() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="existing-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        )
    )

    result = publish_trust_packet(
        request=_request(expected_head_sha="existing-head-sha"),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.UPDATED
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/22"
    assert client.writes[0]["expected_head_sha"] == "existing-head-sha"


def test_publish_refuses_stale_expected_head_without_writing() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="newer-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        )
    )

    result = publish_trust_packet(
        request=_request(expected_head_sha="old-head-sha"),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.STALE_HEAD
    assert result.error_code == "TP_GITHUB_STALE_HEAD"
    assert client.writes == []


def test_publish_refuses_unsafe_existing_pr_url_without_writing() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://evil.example/swish/agent-skills/pull/22",
            head_sha="existing-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        )
    )

    result = publish_trust_packet(
        request=_request(expected_head_sha="existing-head-sha"),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.UNSAFE_PR_URL
    assert result.error_code == "TP_GITHUB_UNSAFE_PR_URL"
    assert client.writes == []


def test_publish_reports_lock_contention_without_writing() -> None:
    client = _FakeGitHubClient()

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(acquired=False),
    )

    assert result.state == GitHubPublishState.LOCKED
    assert result.error_code == "TP_GITHUB_PUBLISH_LOCKED"
    assert client.writes == []


def test_publish_requires_actions_enabled_before_writing() -> None:
    client = _FakeGitHubClient(actions_enabled=False)

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.ACTIONS_DISABLED
    assert result.error_code == "TP_GITHUB_ACTIONS_DISABLED"
    assert client.writes == []


def test_publish_rejects_unexpected_artifact_without_writing(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    (artifact_root / ".env").write_text("SECRET=value\n", encoding="utf-8")
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="unexpected trust packet artifact"):
        publish_trust_packet(
            request=_request(artifact_root=artifact_root),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


def test_publish_rejects_symlink_artifact_without_writing(tmp_path: Path) -> None:
    artifact_root = _copy_fixture(tmp_path)
    linked_review = artifact_root / "REVIEW.md"
    linked_review.unlink()
    linked_review.symlink_to(FIXTURE_ROOT / "REVIEW.md")
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="symlink"):
        publish_trust_packet(
            request=_request(artifact_root=artifact_root),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


def test_publish_existing_pr_requires_expected_head_without_writing() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="existing-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        )
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.STALE_HEAD
    assert result.error_code == "TP_GITHUB_STALE_HEAD"
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/22"
    assert result.head_sha == "existing-head-sha"
    assert client.writes == []


def test_publish_rejects_request_skill_slug_mismatch_before_lock_or_write(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    client = _FakeGitHubClient()
    lock = _MemoryPublishLock()

    with pytest.raises(ValueError, match="skill_slug"):
        publish_trust_packet(
            request=_request(
                artifact_root=artifact_root,
                skill_slug="refund_eligibility_v2",
            ),
            client=client,
            publish_lock=lock,
        )

    assert lock.keys == []
    assert client.writes == []


def test_publish_rejects_request_source_bundle_hash_mismatch_before_writing(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="source_bundle_hash"):
        publish_trust_packet(
            request=_request(
                artifact_root=artifact_root,
                source_bundle_hash=(
                    "sha256:"
                    "2222222222222222222222222222222222222222222222222222222222222222"
                ),
            ),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


def test_publish_rejects_packet_source_bundle_hash_mismatch_before_writing(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    packet_path = artifact_root / "trust_packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    packet["source_bundle_hash"] = (
        "sha256:2222222222222222222222222222222222222222222222222222222222222222"
    )
    packet_path.write_text(json.dumps(packet), encoding="utf-8")
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="source_bundle_hash"):
        publish_trust_packet(
            request=_request(artifact_root=artifact_root),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


def test_publish_reports_closed_existing_pr_without_writing() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="closed-head-sha",
            state=GitHubPullRequestState.CLOSED,
            merged=False,
        )
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.PR_CLOSED
    assert result.error_code == "TP_GITHUB_PR_CLOSED"
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/22"
    assert result.head_sha == "closed-head-sha"
    assert client.writes == []


def test_publish_reports_merged_existing_pr_without_writing() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="merged-head-sha",
            state=GitHubPullRequestState.CLOSED,
            merged=True,
        )
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.PR_MERGED
    assert result.error_code == "TP_GITHUB_PR_MERGED"
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/22"
    assert result.head_sha == "merged-head-sha"
    assert client.writes == []


@pytest.mark.parametrize(
    ("state", "merged"),
    [
        (GitHubPullRequestState.CLOSED, False),
        (GitHubPullRequestState.CLOSED, True),
    ],
)
def test_publish_rejects_unsafe_closed_or_merged_pr_url_without_leaking_url(
    state: GitHubPullRequestState,
    merged: bool,
) -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://evil.example/swish/agent-skills/pull/22",
            head_sha="closed-head-sha",
            state=state,
            merged=merged,
        )
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.UNSAFE_PR_URL
    assert result.error_code == "TP_GITHUB_UNSAFE_PR_URL"
    assert result.pr_url is None
    assert client.writes == []


def test_publish_rejects_unsafe_created_pr_url_without_leaking_url() -> None:
    client = _FakeGitHubClient()
    client.created_pr_url = "https://evil.example/swish/agent-skills/pull/17"

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.UNSAFE_PR_URL
    assert result.error_code == "TP_GITHUB_UNSAFE_PR_URL"
    assert result.pr_url is None
    assert client.writes[0]["branch_key"] == result.branch_key


@pytest.mark.parametrize(
    ("operation", "error_name", "expected_state", "expected_code"),
    [
        (
            "repository_actions_enabled",
            "app_uninstalled",
            GitHubPublishState.APP_UNINSTALLED,
            "TP_GITHUB_APP_UNINSTALLED",
        ),
        (
            "get_open_pull_request",
            "repo_moved",
            GitHubPublishState.REPO_MOVED,
            "TP_GITHUB_REPO_MOVED",
        ),
        (
            "upsert_branch_files",
            "branch_deleted",
            GitHubPublishState.BRANCH_DELETED,
            "TP_GITHUB_BRANCH_DELETED",
        ),
        (
            "create_draft_pull_request",
            "permission_denied",
            GitHubPublishState.PERMISSION_DENIED,
            "TP_GITHUB_PERMISSION_DENIED",
        ),
        (
            "create_draft_pull_request",
            "unknown_error",
            GitHubPublishState.PR_INACCESSIBLE,
            "TP_GITHUB_PR_INACCESSIBLE",
        ),
    ],
)
def test_publish_classifies_client_errors(
    operation: str,
    error_name: str,
    expected_state: GitHubPublishState,
    expected_code: str,
) -> None:
    client = _FakeGitHubClient(
        failures={
            operation: GitHubPublishClientError(
                error_name,
                pr_url="https://github.com/swish/agent-skills/pull/17",
                head_sha="error-head-sha",
            )
        }
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == expected_state
    assert result.error_code == expected_code
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/17"
    assert result.head_sha == "error-head-sha"


def test_publish_classifies_update_body_client_error() -> None:
    client = _FakeGitHubClient(
        existing_pr=GitHubPullRequest(
            number=22,
            url="https://github.com/swish/agent-skills/pull/22",
            head_sha="existing-head-sha",
            state=GitHubPullRequestState.OPEN,
            merged=False,
        ),
        failures={
            "update_pull_request_body": GitHubPublishClientError(
                "rate_limited",
                pr_url="https://github.com/swish/agent-skills/pull/22",
                head_sha="existing-head-sha",
            )
        },
    )

    result = publish_trust_packet(
        request=_request(expected_head_sha="existing-head-sha"),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.RATE_LIMITED
    assert result.error_code == "TP_GITHUB_RATE_LIMITED"
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/22"
    assert result.head_sha == "existing-head-sha"


def test_publish_does_not_leak_unsafe_client_error_pr_url() -> None:
    client = _FakeGitHubClient(
        failures={
            "get_open_pull_request": GitHubPublishClientError(
                "pr_inaccessible",
                pr_url="https://evil.example/swish/agent-skills/pull/17",
                head_sha="error-head-sha",
            )
        }
    )

    result = publish_trust_packet(
        request=_request(),
        client=client,
        publish_lock=_MemoryPublishLock(),
    )

    assert result.state == GitHubPublishState.PR_INACCESSIBLE
    assert result.error_code == "TP_GITHUB_PR_INACCESSIBLE"
    assert result.pr_url is None
    assert result.head_sha == "error-head-sha"


def test_publish_rejects_approved_sources_sidecar_mismatch_without_writing(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    sidecar_path = artifact_root / "approved_sources.json"
    approved_sources = json.loads(sidecar_path.read_text(encoding="utf-8"))
    approved_sources[0]["title"] = "Tampered title"
    sidecar_path.write_text(json.dumps(approved_sources), encoding="utf-8")
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="approved_sources.json"):
        publish_trust_packet(
            request=_request(artifact_root=artifact_root),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


def test_publish_rejects_sources_sidecar_mismatch_without_writing(
    tmp_path: Path,
) -> None:
    artifact_root = _copy_fixture(tmp_path)
    sidecar_path = artifact_root / "sources.json"
    sources = json.loads(sidecar_path.read_text(encoding="utf-8"))
    sources[0]["title"] = "Tampered title"
    sidecar_path.write_text(json.dumps(sources), encoding="utf-8")
    client = _FakeGitHubClient()

    with pytest.raises(ValueError, match="sources.json"):
        publish_trust_packet(
            request=_request(artifact_root=artifact_root),
            client=client,
            publish_lock=_MemoryPublishLock(),
        )

    assert client.writes == []


# ---------------------------------------------------------------------------
# T7 publisher tests: manifest.sha256 allowlist
# ---------------------------------------------------------------------------


def _publisher_snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_notion_refund_policy",
                source_type=SourceType.NOTION,
                tenant_id="tenant_swish",
                connector_id=11,
                credential_id=22,
                document_id="notion://refund-policy",
                chunk_id=3,
                chunk_version="2026-05-18T00:00:00Z",
                content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                acl_snapshot=("group:swish-support",),
                allowed_data_points=("refund_window_days", "refund_policy_url"),
                approved_excerpt="Refunds are available within 7 days.",
                approved_excerpt_hash="sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                approved_by="lead@swish.example",
                approved_at="2026-05-18T00:00:00Z",
            ),
        ),
    )


def _publisher_codegen_spec() -> trust_packet_artifacts.DraftSkillArtifactSpec:
    from onyx.skills.trust_packet.artifact_specs import DraftEvidenceInput
    from onyx.skills.trust_packet.artifact_specs import DraftPilotCaseInput
    from onyx.skills.trust_packet.artifact_specs import DraftPolicyClaimInput
    from onyx.skills.trust_packet.artifact_specs import DraftReviewCopy
    from onyx.skills.trust_packet.artifact_specs import DraftRuntimeProfileSpec
    from onyx.skills.trust_packet.artifact_specs import DraftSkillBehaviorSpec

    return trust_packet_artifacts.DraftSkillArtifactSpec(
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility",
        approved_source_snapshot=_publisher_snapshot(),
        generated_at="2026-05-18T12:00:00Z",
        behavior=DraftSkillBehaviorSpec(
            summary="Decide refund eligibility.",
            decision_rules=("Eligible if within 7 days.",),
            escalation_notes=("Escalate if facts missing.",),
        ),
        runtime_profiles=(
            DraftRuntimeProfileSpec(
                runtime="payments",
                owner="swish",
                install_instructions="Install the skill.",
                test_instructions="Run pilot cases.",
                guidance_lines=("Follow the guide.",),
            ),
        ),
        scripts=(
            DraftSkillScriptSpec(
                path="scripts/refund.py",
                content=GOOD_RAZORPAY_REFUND_SCRIPT,
                executable=True,
            ),
        ),
        capability_manifest=DraftCapabilityManifestSpec(
            runtime="payments",
            entrypoint="scripts/refund.py",
            description="Razorpay TEST-mode refund.",
            allowed_hosts=("api.razorpay.com",),
            allowed_endpoints=(
                format_endpoint("POST", "/v1/payments/{payment_id}/refund"),
            ),
            required_env_vars=("RAZORPAY_KEY_ID",),
            reversible=True,
            action="razorpay.refund.create",
        ),
        claims=(
            DraftPolicyClaimInput(
                id="claim_1",
                text="Eligible if within 7 days.",
                evidence_ids=("evidence_1",),
            ),
        ),
        evidence=(
            DraftEvidenceInput(
                id="evidence_1",
                source_id="src_notion_refund_policy",
                claim_ids=("claim_1",),
                retrieval_snippet="Refunds within 7 days.",
                synced_at="2026-05-18T00:00:00Z",
                content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            ),
        ),
        deterministic_tests=(
            DraftPilotCaseInput(
                id="test_1",
                name="within window",
                expected_behavior="eligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_2",
                name="outside window",
                expected_behavior="ineligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_3",
                name="missing receipt",
                expected_behavior="needs_escalation",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_4",
                name="duplicate payment",
                expected_behavior="eligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_5",
                name="missing item",
                expected_behavior="needs_escalation",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
        ),
        review_copy=DraftReviewCopy(
            summary="Draft review packet.",
            merge_risks=("Draft only.",),
            reviewer_checklist=("Confirm sources.",),
        ),
    )


def test_codegen_tree_with_sidecar_passes_collect_publishable_paths(
    tmp_path: Path,
) -> None:
    root = trust_packet_artifacts.write_draft_skill_artifacts(
        output_root=tmp_path, spec=_publisher_codegen_spec()
    )
    publishable = _collect_publishable_paths(root)
    relative_names = {p.relative_to(root).as_posix() for p in publishable}
    assert "scripts/manifest.sha256" in relative_names
    assert "scripts/manifest.json" in relative_names
    assert "scripts/refund.py" in relative_names


def test_placeholder_tree_does_not_contain_sidecar(tmp_path: Path) -> None:
    from onyx.skills.trust_packet.artifacts import _placeholder_capability_manifest
    from onyx.skills.trust_packet.artifacts import _placeholder_script_spec

    script = _placeholder_script_spec()
    from onyx.skills.trust_packet.artifact_specs import DraftEvidenceInput
    from onyx.skills.trust_packet.artifact_specs import DraftPilotCaseInput
    from onyx.skills.trust_packet.artifact_specs import DraftPolicyClaimInput
    from onyx.skills.trust_packet.artifact_specs import DraftReviewCopy
    from onyx.skills.trust_packet.artifact_specs import DraftRuntimeProfileSpec
    from onyx.skills.trust_packet.artifact_specs import DraftSkillBehaviorSpec

    spec = trust_packet_artifacts.DraftSkillArtifactSpec(
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility",
        approved_source_snapshot=_publisher_snapshot(),
        generated_at="2026-05-18T12:00:00Z",
        behavior=DraftSkillBehaviorSpec(
            summary="Decide refund eligibility.",
            decision_rules=("Eligible if within 7 days.",),
            escalation_notes=("Escalate if facts missing.",),
        ),
        runtime_profiles=(
            DraftRuntimeProfileSpec(
                runtime="elevenlabs",
                owner="swish",
                install_instructions="Install the skill.",
                test_instructions="Run pilot cases.",
                guidance_lines=("Follow the guide.",),
            ),
        ),
        scripts=(script,),
        capability_manifest=_placeholder_capability_manifest(runtime="elevenlabs"),
        claims=(
            DraftPolicyClaimInput(
                id="claim_1",
                text="Eligible if within 7 days.",
                evidence_ids=("evidence_1",),
            ),
        ),
        evidence=(
            DraftEvidenceInput(
                id="evidence_1",
                source_id="src_notion_refund_policy",
                claim_ids=("claim_1",),
                retrieval_snippet="Refunds within 7 days.",
                synced_at="2026-05-18T00:00:00Z",
                content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            ),
        ),
        deterministic_tests=(
            DraftPilotCaseInput(
                id="test_1",
                name="within window",
                expected_behavior="eligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_2",
                name="outside window",
                expected_behavior="ineligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_3",
                name="missing receipt",
                expected_behavior="needs_escalation",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_4",
                name="duplicate payment",
                expected_behavior="eligible",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
            DraftPilotCaseInput(
                id="test_5",
                name="missing item",
                expected_behavior="needs_escalation",
                claim_ids=("claim_1",),
                evidence_ids=("evidence_1",),
            ),
        ),
        review_copy=DraftReviewCopy(
            summary="Draft review packet.",
            merge_risks=("Draft only.",),
            reviewer_checklist=("Confirm sources.",),
        ),
    )
    root = trust_packet_artifacts.write_draft_skill_artifacts(
        output_root=tmp_path, spec=spec
    )
    publishable = _collect_publishable_paths(root)
    relative_names = {p.relative_to(root).as_posix() for p in publishable}
    assert "scripts/manifest.sha256" not in relative_names
