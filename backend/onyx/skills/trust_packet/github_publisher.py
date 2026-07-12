"""GitHub publishing helpers for trust-packet draft PRs."""

from __future__ import annotations

import json
import re
from enum import StrEnum
from pathlib import Path
from typing import Final
from typing import Protocol
from urllib.parse import urlparse

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from onyx.skills.trust_packet.github_artifacts import render_exact_head_workflow
from onyx.skills.trust_packet.github_artifacts import render_pr_body
from onyx.skills.trust_packet.github_artifacts import TRUST_PACKET_WORKFLOW_PATH
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.validator import validate_trust_packet_folder

_HASH_PATTERN = re.compile(r"^sha256:([a-f0-9]{64})$")
_SKILL_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_PR_NUMBER_PATTERN = re.compile(r"^[1-9][0-9]*$")
_ROOT_PUBLISH_FILES: Final[frozenset[str]] = frozenset(
    {
        "trust_packet.json",
        "SKILL.md",
        "approved_sources.json",
        "sources.json",
        "edge_cases.md",
        "REVIEW.md",
    }
)
_RUNTIME_PROFILE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*\.md$")
_TEST_FILE_PATTERN = re.compile(r"^test_[A-Za-z0-9_]+\.py$")
_SCRIPT_FILE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*\.py$")


class GitHubPublishState(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    STALE_HEAD = "stale_head"
    LOCKED = "locked"
    UNSAFE_PR_URL = "unsafe_pr_url"
    PERMISSION_DENIED = "permission_denied"
    APP_UNINSTALLED = "app_uninstalled"
    ACTIONS_DISABLED = "actions_disabled"
    RATE_LIMITED = "rate_limited"
    PR_CLOSED = "pr_closed"
    PR_MERGED = "pr_merged"
    BRANCH_DELETED = "branch_deleted"
    REPO_MOVED = "repo_moved"
    PR_INACCESSIBLE = "pr_inaccessible"
    CHECK_STALE = "check_stale"
    PUBLISH_NOT_CONFIGURED = "publish_not_configured"


class GitHubPullRequestState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class GitHubRepoTarget(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    owner: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    repo: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")


V2_AUTHORING_GITHUB_TARGET = GitHubRepoTarget(owner="parthgupta812", repo="Skills")


class GitHubPullRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    number: int = Field(gt=0)
    url: str
    head_sha: str = Field(min_length=1)
    state: GitHubPullRequestState
    merged: bool


class GitHubPublishRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    target: GitHubRepoTarget
    artifact_root: Path
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    run_id: str = Field(min_length=1)
    expected_head_sha: str | None = None


class GitHubPublishResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    state: GitHubPublishState
    branch_key: str
    pr_url: str | None = None
    head_sha: str | None = None
    error_code: str | None = None


class GitHubPublishClientError(Exception):
    def __init__(
        self,
        error_name: str,
        *,
        pr_url: str | None = None,
        head_sha: str | None = None,
    ) -> None:
        super().__init__(error_name)
        self.error_name = error_name
        self.pr_url = pr_url
        self.head_sha = head_sha


class TrustPacketGitHubClient(Protocol):
    # Return the matching trust-packet PR for this branch key even when it is
    # closed or merged, so publisher state projection can remain explicit.
    def get_open_pull_request(self, branch_key: str) -> GitHubPullRequest | None: ...

    def repository_actions_enabled(self) -> bool: ...

    def upsert_branch_files(
        self,
        *,
        branch_key: str,
        expected_head_sha: str | None,
        files: dict[str, str],
    ) -> str: ...

    def create_draft_pull_request(
        self,
        *,
        branch_key: str,
        title: str,
        body: str,
    ) -> GitHubPullRequest: ...

    def update_pull_request_body(
        self,
        *,
        number: int,
        body: str,
    ) -> None: ...


class PublishLock(Protocol):
    def acquire(self, branch_key: str) -> bool: ...

    def release(self, branch_key: str) -> None: ...


def derive_publish_branch_key(*, skill_slug: str, source_bundle_hash: str) -> str:
    if not _SKILL_SLUG_PATTERN.fullmatch(skill_slug):
        raise ValueError(f"skill_slug is not safe for a branch key: {skill_slug!r}")
    match = _HASH_PATTERN.fullmatch(source_bundle_hash)
    if match is None:
        raise ValueError(
            "source_bundle_hash must use sha256:<64 lowercase hex characters>"
        )
    return f"skilllayer/{skill_slug}/{match.group(1)}"


def is_safe_github_pr_url(url: str | None, target: GitHubRepoTarget) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    if parsed.netloc != "github.com":
        return False
    if parsed.params or parsed.query or parsed.fragment:
        return False
    expected_prefix = f"/{target.owner}/{target.repo}/pull/"
    if not parsed.path.startswith(expected_prefix):
        return False
    pr_number = parsed.path.removeprefix(expected_prefix)
    return _PR_NUMBER_PATTERN.fullmatch(pr_number) is not None


def publish_trust_packet(
    *,
    request: GitHubPublishRequest,
    client: TrustPacketGitHubClient,
    publish_lock: PublishLock,
) -> GitHubPublishResult:
    branch_key = derive_publish_branch_key(
        skill_slug=request.skill_slug,
        source_bundle_hash=request.source_bundle_hash,
    )
    publishable_paths = _collect_publishable_paths(request.artifact_root)
    validation = validate_trust_packet_folder(request.artifact_root)
    if not validation.is_valid:
        validation_message = (
            validation.issues[0].message
            if validation.issues
            else "Invalid trust packet folder"
        )
        raise ValueError(validation_message)

    packet = TrustPacket.model_validate_json(
        (request.artifact_root / "trust_packet.json").read_text(encoding="utf-8")
    )
    _validate_request_matches_packet(request, packet)
    _validate_sidecars_match_packet(request.artifact_root, packet)

    if not publish_lock.acquire(branch_key):
        return _error_result(
            GitHubPublishState.LOCKED,
            branch_key,
            "TP_GITHUB_PUBLISH_LOCKED",
        )
    try:
        try:
            actions_enabled = client.repository_actions_enabled()
        except GitHubPublishClientError as exc:
            return _classify_client_error(exc, branch_key, request.target)
        if not actions_enabled:
            return _error_result(
                GitHubPublishState.ACTIONS_DISABLED,
                branch_key,
                "TP_GITHUB_ACTIONS_DISABLED",
            )

        try:
            existing_pr = client.get_open_pull_request(branch_key)
        except GitHubPublishClientError as exc:
            return _classify_client_error(exc, branch_key, request.target)
        if existing_pr is not None:
            if not is_safe_github_pr_url(existing_pr.url, request.target):
                return _error_result(
                    GitHubPublishState.UNSAFE_PR_URL,
                    branch_key,
                    "TP_GITHUB_UNSAFE_PR_URL",
                )
            closed_state = _closed_pr_result(existing_pr, branch_key)
            if closed_state is not None:
                return closed_state
            if request.expected_head_sha is None:
                return _error_result(
                    GitHubPublishState.STALE_HEAD,
                    branch_key,
                    "TP_GITHUB_STALE_HEAD",
                    pr_url=existing_pr.url,
                    head_sha=existing_pr.head_sha,
                )
            if request.expected_head_sha != existing_pr.head_sha:
                return _error_result(
                    GitHubPublishState.STALE_HEAD,
                    branch_key,
                    "TP_GITHUB_STALE_HEAD",
                    pr_url=existing_pr.url,
                    head_sha=existing_pr.head_sha,
                )

        files = _publish_files(
            request.artifact_root,
            request.skill_slug,
            publishable_paths,
        )
        body = render_pr_body(
            packet=packet,
            run_id=request.run_id,
            branch_key=branch_key,
            artifact_root=request.artifact_root,
        )
        try:
            head_sha = client.upsert_branch_files(
                branch_key=branch_key,
                expected_head_sha=request.expected_head_sha,
                files=files,
            )
        except GitHubPublishClientError as exc:
            return _classify_client_error(exc, branch_key, request.target)

        try:
            if existing_pr is None:
                created_pr = client.create_draft_pull_request(
                    branch_key=branch_key,
                    title=f"{request.skill_slug} trust packet",
                    body=body,
                )
                if not is_safe_github_pr_url(created_pr.url, request.target):
                    return _error_result(
                        GitHubPublishState.UNSAFE_PR_URL,
                        branch_key,
                        "TP_GITHUB_UNSAFE_PR_URL",
                    )
                return GitHubPublishResult(
                    state=GitHubPublishState.CREATED,
                    branch_key=branch_key,
                    pr_url=created_pr.url,
                    head_sha=head_sha,
                )

            client.update_pull_request_body(number=existing_pr.number, body=body)
        except GitHubPublishClientError as exc:
            return _classify_client_error(exc, branch_key, request.target)
        return GitHubPublishResult(
            state=GitHubPublishState.UPDATED,
            branch_key=branch_key,
            pr_url=existing_pr.url,
            head_sha=head_sha,
        )
    finally:
        publish_lock.release(branch_key)


def _collect_publishable_paths(artifact_root: Path) -> tuple[Path, ...]:
    if artifact_root.is_symlink():
        raise ValueError("trust packet artifact root must not be a symlink")

    root = artifact_root.resolve(strict=True)
    publishable_paths: list[Path] = []
    for path in sorted(artifact_root.rglob("*"), key=lambda item: item.as_posix()):
        if _is_ignored_generated_path(path):
            continue
        if path.is_symlink():
            relative = path.relative_to(artifact_root).as_posix()
            raise ValueError(f"trust packet artifact must not be a symlink: {relative}")
        if path.is_dir():
            continue
        if not path.is_file():
            relative = path.relative_to(artifact_root).as_posix()
            raise ValueError(f"unexpected trust packet artifact: {relative}")

        resolved_path = path.resolve(strict=True)
        if not resolved_path.is_relative_to(root):
            relative = path.relative_to(artifact_root).as_posix()
            raise ValueError(f"trust packet artifact escapes root: {relative}")

        relative = path.relative_to(artifact_root)
        if not _is_allowed_publish_relative_path(relative):
            raise ValueError(f"unexpected trust packet artifact: {relative.as_posix()}")
        publishable_paths.append(path)

    return tuple(publishable_paths)


def _publish_files(
    artifact_root: Path,
    skill_slug: str,
    publishable_paths: tuple[Path, ...],
) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in publishable_paths:
        relative = path.relative_to(artifact_root)
        files[f"{skill_slug}/{relative.as_posix()}"] = path.read_text(encoding="utf-8")
    files[TRUST_PACKET_WORKFLOW_PATH] = render_exact_head_workflow(
        skill_slug=skill_slug
    )
    return files


def _is_ignored_generated_path(path: Path) -> bool:
    return path.suffix == ".pyc" or "__pycache__" in path.parts


def _is_allowed_publish_relative_path(relative: Path) -> bool:
    parts = relative.parts
    if len(parts) == 1:
        return parts[0] in _ROOT_PUBLISH_FILES
    if len(parts) != 2:
        return False

    directory, filename = parts
    if directory == "tests":
        return _TEST_FILE_PATTERN.fullmatch(filename) is not None
    if directory == "runtimes":
        return _RUNTIME_PROFILE_PATTERN.fullmatch(filename) is not None
    if directory == "scripts":
        return (
            filename in {"manifest.json", "manifest.sha256"}
            or _SCRIPT_FILE_PATTERN.fullmatch(filename) is not None
        )
    return False


def _validate_request_matches_packet(
    request: GitHubPublishRequest,
    packet: TrustPacket,
) -> None:
    if request.skill_slug != packet.skill_slug:
        raise ValueError("request skill_slug must match trust_packet.json")
    if request.source_bundle_hash != packet.source_bundle_hash:
        raise ValueError("request source_bundle_hash must match trust_packet.json")


def _validate_sidecars_match_packet(artifact_root: Path, packet: TrustPacket) -> None:
    approved_sources = _read_json(artifact_root / "approved_sources.json")
    if approved_sources != packet.model_dump(mode="json")["approved_sources"]:
        raise ValueError("approved_sources.json must match trust_packet.json")

    source_by_id = {source.source_id: source for source in packet.approved_sources}
    expected_sources: list[dict[str, object]] = []
    for evidence in packet.evidence:
        source = source_by_id[evidence.source_id]
        expected_sources.append(
            {
                "claim_ids": evidence.claim_ids,
                "id": evidence.id,
                "source_id": evidence.source_id,
                "source_type": source.source_type.value,
                "title": source.title,
            }
        )
    if _read_json(artifact_root / "sources.json") != expected_sources:
        raise ValueError("sources.json must match trust_packet.json")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _closed_pr_result(
    pr: GitHubPullRequest,
    branch_key: str,
) -> GitHubPublishResult | None:
    if pr.merged:
        return _error_result(
            GitHubPublishState.PR_MERGED,
            branch_key,
            "TP_GITHUB_PR_MERGED",
            pr_url=pr.url,
            head_sha=pr.head_sha,
        )
    if pr.state == GitHubPullRequestState.CLOSED:
        return _error_result(
            GitHubPublishState.PR_CLOSED,
            branch_key,
            "TP_GITHUB_PR_CLOSED",
            pr_url=pr.url,
            head_sha=pr.head_sha,
        )
    return None


def _error_result(
    state: GitHubPublishState,
    branch_key: str,
    error_code: str,
    *,
    pr_url: str | None = None,
    head_sha: str | None = None,
) -> GitHubPublishResult:
    return GitHubPublishResult(
        state=state,
        branch_key=branch_key,
        pr_url=pr_url,
        head_sha=head_sha,
        error_code=error_code,
    )


def _classify_client_error(
    exc: GitHubPublishClientError,
    branch_key: str,
    target: GitHubRepoTarget,
) -> GitHubPublishResult:
    safe_pr_url = exc.pr_url if is_safe_github_pr_url(exc.pr_url, target) else None
    return classify_github_publish_error(
        error_name=exc.error_name,
        branch_key=branch_key,
        pr_url=safe_pr_url,
        head_sha=exc.head_sha,
    )


_ERROR_CLASSIFICATION: dict[str, tuple[GitHubPublishState, str]] = {
    "permission_denied": (
        GitHubPublishState.PERMISSION_DENIED,
        "TP_GITHUB_PERMISSION_DENIED",
    ),
    "app_uninstalled": (
        GitHubPublishState.APP_UNINSTALLED,
        "TP_GITHUB_APP_UNINSTALLED",
    ),
    "rate_limited": (
        GitHubPublishState.RATE_LIMITED,
        "TP_GITHUB_RATE_LIMITED",
    ),
    "branch_deleted": (
        GitHubPublishState.BRANCH_DELETED,
        "TP_GITHUB_BRANCH_DELETED",
    ),
    "repo_moved": (
        GitHubPublishState.REPO_MOVED,
        "TP_GITHUB_REPO_MOVED",
    ),
    "pr_inaccessible": (
        GitHubPublishState.PR_INACCESSIBLE,
        "TP_GITHUB_PR_INACCESSIBLE",
    ),
    "actions_disabled": (
        GitHubPublishState.ACTIONS_DISABLED,
        "TP_GITHUB_ACTIONS_DISABLED",
    ),
    "check_stale": (
        GitHubPublishState.CHECK_STALE,
        "TP_GITHUB_CHECK_STALE",
    ),
    "unknown_error": (
        GitHubPublishState.PR_INACCESSIBLE,
        "TP_GITHUB_PR_INACCESSIBLE",
    ),
}


def classify_github_publish_error(
    *,
    error_name: str,
    branch_key: str,
    pr_url: str | None,
    head_sha: str | None,
) -> GitHubPublishResult:
    state, code = _ERROR_CLASSIFICATION.get(
        error_name,
        (GitHubPublishState.PR_INACCESSIBLE, "TP_GITHUB_PR_INACCESSIBLE"),
    )
    return _error_result(
        state,
        branch_key,
        code,
        pr_url=pr_url,
        head_sha=head_sha,
    )
