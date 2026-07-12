"""Delete a published trust-packet skill from the GitHub Skills repo.

Called synchronously by the reviewer DELETE route BEFORE any DB rows are
removed, so a GitHub failure aborts the whole delete with nothing half-done.

GUARDRAIL EXCEPTION: `/app/skills` is normally a reviewer-only surface that
never pushes to GitHub. Committing a folder deletion to the Skills repo's
default branch here is a deliberate, user-requested exception, scoped strictly
to deletion (never creation, approval, or runtime activation).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast
from typing import Protocol
from urllib.parse import urlparse

from github import Github
from github import UnknownObjectException
from github.ContentFile import ContentFile
from github.Repository import Repository
from sqlalchemy.orm import Session

from onyx.db.github_install import get_github_install
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.trust_packet_projection import list_projection_cache_entries_for_skill
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.github_auth import GITHUB_APP_PRIVATE_KEY_ENV
from onyx.skills.trust_packet.github_auth import mint_installation_token
from onyx.skills.trust_packet.github_publisher import derive_publish_branch_key
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url

logger = logging.getLogger("onyx.skills.trust_packet")

# Open (deletable-by-close) publish states.
_OPEN_PUBLISH_STATES: frozenset[GitHubPublishState] = frozenset(
    {GitHubPublishState.CREATED, GitHubPublishState.UPDATED}
)
# States that imply a `skilllayer/{slug}/{hash}` branch was actually pushed, so
# a best-effort ref delete is worth attempting. Excludes states where no branch
# was ever created (e.g. PUBLISH_NOT_CONFIGURED, PERMISSION_DENIED).
_BRANCH_PUSHED_STATES: frozenset[GitHubPublishState] = frozenset(
    {
        GitHubPublishState.CREATED,
        GitHubPublishState.UPDATED,
        GitHubPublishState.STALE_HEAD,
        GitHubPublishState.CHECK_STALE,
        GitHubPublishState.PR_CLOSED,
        GitHubPublishState.PR_MERGED,
    }
)


class SkillRepoDeleter(Protocol):
    def close_pull_request(self, number: int) -> None: ...

    def delete_branch(self, branch_key: str) -> None: ...

    def delete_folder_on_default_branch(self, folder: str) -> None: ...


@dataclass(frozen=True)
class _RepoDeletionPlan:
    target: GitHubRepoTarget
    open_pr_numbers: tuple[int, ...]
    branch_keys: tuple[str, ...]
    merged: bool

    @property
    def has_work(self) -> bool:
        return bool(self.open_pr_numbers or self.branch_keys or self.merged)


def _pr_number_from_safe_url(url: str) -> int | None:
    segment = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    return int(segment) if segment.isdigit() else None


def _safe_publish_state(raw: str) -> GitHubPublishState | None:
    try:
        return GitHubPublishState(raw)
    except ValueError:
        return None


def _plan_repo_deletion(
    rows: list[TrustPacketProjectionCache],
) -> _RepoDeletionPlan | None:
    if not rows:
        return None

    target = GitHubRepoTarget(
        owner=rows[0].github_target_owner,
        repo=rows[0].github_target_repo,
    )
    open_pr_numbers: list[int] = []
    branch_keys: set[str] = set()
    merged = False

    for row in rows:
        # ponytail: scope every collected artifact (branches + merged folder, not
        # just PRs) to the chosen target. A slug's rows share one authoring target
        # today, so this only skips hypothetical cross-repo history; if the
        # authoring target ever versions per-row, group rows by (owner, repo) and
        # run one plan per target instead.
        if (row.github_target_owner, row.github_target_repo) != (
            target.owner,
            target.repo,
        ):
            continue
        state = _safe_publish_state(row.publish_state)
        if state is None:
            continue
        if state in _BRANCH_PUSHED_STATES:
            try:
                branch_keys.add(
                    derive_publish_branch_key(
                        skill_slug=row.skill_slug,
                        source_bundle_hash=row.source_bundle_hash,
                    )
                )
            except ValueError:
                pass
        if state is GitHubPublishState.PR_MERGED:
            merged = True
        if state in _OPEN_PUBLISH_STATES and is_safe_github_pr_url(row.pr_url, target):
            assert row.pr_url is not None  # is_safe_github_pr_url rejects None
            number = _pr_number_from_safe_url(row.pr_url)
            if number is not None:
                open_pr_numbers.append(number)

    return _RepoDeletionPlan(
        target=target,
        open_pr_numbers=tuple(open_pr_numbers),
        branch_keys=tuple(sorted(branch_keys)),
        merged=merged,
    )


def _execute_repo_deletion(
    deleter: SkillRepoDeleter,
    plan: _RepoDeletionPlan,
    *,
    skill_slug: str,
) -> None:
    """Run the plan. Closing PRs and removing the merged folder are hard steps —
    any failure aborts (raises). Branch cleanup is best-effort and never aborts.
    """
    try:
        for number in plan.open_pr_numbers:
            deleter.close_pull_request(number)
        if plan.merged:
            deleter.delete_folder_on_default_branch(skill_slug)
    except OnyxError:
        # e.g. a failed token mint — a typed signal; propagate as-is so the
        # route aborts before deleting DB rows.
        raise
    except Exception as exc:
        logger.warning(
            "GitHub skill deletion failed slug=%s exception_type=%s",
            skill_slug,
            type(exc).__name__,
        )
        raise OnyxError(
            OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED,
            "Failed to delete the skill from the Skills repo. Please retry.",
        ) from None

    for branch_key in plan.branch_keys:
        try:
            deleter.delete_branch(branch_key)
        except Exception as exc:
            logger.warning(
                "Best-effort branch cleanup failed slug=%s exception_type=%s",
                skill_slug,
                type(exc).__name__,
            )


def _as_content_list(result: ContentFile | list[ContentFile]) -> list[ContentFile]:
    """Normalize a PyGithub `get_contents` result (single file or listing) to a
    list, so the deletion walk has one concrete element type to reason about.
    """
    # isinstance on the non-final ContentFile leaves ty an intersection branch;
    # cast resolves it to the concrete list element type.
    if isinstance(result, list):
        return cast(list[ContentFile], result)
    return [result]


class GitHubSkillFolderDeleter:
    """PyGithub-backed `SkillRepoDeleter`. 404s are swallowed (idempotent)."""

    def __init__(
        self,
        *,
        token_fn: Callable[[], str],
        target: GitHubRepoTarget,
    ) -> None:
        self._token_fn = token_fn
        self._target = target
        self._repo: Repository | None = None

    def _repository(self) -> Repository:
        if self._repo is None:
            client = Github(self._token_fn(), per_page=100)
            self._repo = client.get_repo(f"{self._target.owner}/{self._target.repo}")
        return self._repo

    def close_pull_request(self, number: int) -> None:
        try:
            self._repository().get_pull(number).edit(state="closed")
        except UnknownObjectException:
            return  # already gone — idempotent

    def delete_branch(self, branch_key: str) -> None:
        try:
            self._repository().get_git_ref(f"heads/{branch_key}").delete()
        except UnknownObjectException:
            return

    def delete_folder_on_default_branch(self, folder: str) -> None:
        repo = self._repository()
        default_branch = repo.default_branch
        try:
            top = repo.get_contents(folder, ref=default_branch)
        except UnknownObjectException:
            return  # folder not on the default branch
        stack: list[ContentFile] = _as_content_list(top)
        files: list[ContentFile] = []
        while stack:
            item = stack.pop()
            if item.type == "dir":
                stack.extend(
                    _as_content_list(repo.get_contents(item.path, ref=default_branch))
                )
            else:
                files.append(item)
        # ponytail: file-by-file delete (one commit each); blob shas stay valid
        # across commits so order is irrelevant. Switch to a single-commit git
        # tree API if skill folders ever grow large.
        for content_file in files:
            try:
                repo.delete_file(
                    path=content_file.path,
                    message=f"Remove {content_file.path} (skill deleted in reviewer UI)",
                    sha=content_file.sha,
                    branch=default_branch,
                )
            except UnknownObjectException:
                continue


def delete_skill_from_github(db_session: Session, *, skill_slug: str) -> None:
    """Remove a skill's PR / branches / merged folder from the Skills repo.

    No-op when the slug was never published. Raises
    OnyxError(TRUST_PACKET_REPO_DELETE_FAILED) (or a typed mint OnyxError) on a
    hard failure so the caller aborts the DB delete.
    """
    rows = list_projection_cache_entries_for_skill(db_session, skill_slug)
    plan = _plan_repo_deletion(rows)
    if plan is None or not plan.has_work:
        return

    install = get_github_install(db_session)
    if install is None:
        raise OnyxError(
            OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED,
            "Cannot delete the skill from the Skills repo: GitHub App is not installed.",
        )
    app_pem = os.environ.get(GITHUB_APP_PRIVATE_KEY_ENV)
    if not app_pem or not app_pem.strip():
        raise OnyxError(
            OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED,
            "Cannot delete the skill from the Skills repo: GitHub App key is not configured.",
        )
    installation_id = int(install.installation_id)

    def _token() -> str:
        return mint_installation_token(app_pem=app_pem, installation_id=installation_id)

    deleter = GitHubSkillFolderDeleter(token_fn=_token, target=plan.target)
    _execute_repo_deletion(deleter, plan, skill_slug=skill_slug)
