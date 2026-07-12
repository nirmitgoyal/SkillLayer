from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.github_delete import _execute_repo_deletion
from onyx.skills.trust_packet.github_delete import _plan_repo_deletion
from onyx.skills.trust_packet.github_delete import _RepoDeletionPlan
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget

OWNER = "acme"
REPO = "Skills"
SLUG = "refund_eligibility"
HASH_A = "sha256:" + "a" * 64
HASH_B = "sha256:" + "b" * 64
PR_URL = f"https://github.com/{OWNER}/{REPO}/pull/17"
UNSAFE_PR_URL = "https://github.com/attacker/Skills/pull/17"


def _row(
    *,
    skill_slug: str = SLUG,
    source_bundle_hash: str = HASH_A,
    publish_state: str = GitHubPublishState.UPDATED.value,
    pr_url: str | None = PR_URL,
    owner: str = OWNER,
    repo: str = REPO,
) -> SimpleNamespace:
    return SimpleNamespace(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        publish_state=publish_state,
        pr_url=pr_url,
        github_target_owner=owner,
        github_target_repo=repo,
    )


class _FakeDeleter:
    def __init__(self, *, fail_on: str | None = None) -> None:
        self.closed: list[int] = []
        self.deleted_branches: list[str] = []
        self.deleted_folders: list[str] = []
        self._fail_on = fail_on

    def close_pull_request(self, number: int) -> None:
        if self._fail_on == "close":
            raise RuntimeError("boom")
        self.closed.append(number)

    def delete_branch(self, branch_key: str) -> None:
        if self._fail_on == "branch":
            raise RuntimeError("boom")
        self.deleted_branches.append(branch_key)

    def delete_folder_on_default_branch(self, folder: str) -> None:
        if self._fail_on == "folder":
            raise RuntimeError("boom")
        self.deleted_folders.append(folder)


def test_plan_returns_none_when_no_rows() -> None:
    assert _plan_repo_deletion([]) is None


def test_plan_collects_open_pr_merged_and_branches() -> None:
    rows = [
        _row(publish_state=GitHubPublishState.UPDATED.value, source_bundle_hash=HASH_A),
        _row(
            publish_state=GitHubPublishState.PR_MERGED.value,
            source_bundle_hash=HASH_B,
            pr_url=None,
        ),
    ]
    plan = _plan_repo_deletion(cast(list, rows))
    assert plan is not None
    assert plan.target == GitHubRepoTarget(owner=OWNER, repo=REPO)
    assert plan.open_pr_numbers == (17,)
    assert plan.merged is True
    assert f"skilllayer/{SLUG}/{'a' * 64}" in plan.branch_keys
    assert f"skilllayer/{SLUG}/{'b' * 64}" in plan.branch_keys
    assert plan.has_work is True


def test_plan_ignores_unsafe_pr_url_and_unpublished_states() -> None:
    rows = [
        _row(publish_state=GitHubPublishState.UPDATED.value, pr_url=UNSAFE_PR_URL),
        _row(
            publish_state=GitHubPublishState.PUBLISH_NOT_CONFIGURED.value,
            source_bundle_hash=HASH_B,
            pr_url=None,
        ),
    ]
    plan = _plan_repo_deletion(cast(list, rows))
    assert plan is not None
    assert plan.open_pr_numbers == ()
    assert plan.merged is False
    # PUBLISH_NOT_CONFIGURED never pushed a branch → not collected
    assert f"skilllayer/{SLUG}/{'b' * 64}" not in plan.branch_keys
    # UPDATED implies a branch was pushed even though the PR URL was unsafe
    assert f"skilllayer/{SLUG}/{'a' * 64}" in plan.branch_keys


def test_execute_closes_prs_deletes_folder_and_branches() -> None:
    plan = _RepoDeletionPlan(
        target=GitHubRepoTarget(owner=OWNER, repo=REPO),
        open_pr_numbers=(17,),
        branch_keys=(f"skilllayer/{SLUG}/{'a' * 64}",),
        merged=True,
    )
    deleter = _FakeDeleter()
    _execute_repo_deletion(deleter, plan, skill_slug=SLUG)
    assert deleter.closed == [17]
    assert deleter.deleted_folders == [SLUG]
    assert deleter.deleted_branches == [f"skilllayer/{SLUG}/{'a' * 64}"]


def test_execute_wraps_hard_failure_as_repo_delete_failed() -> None:
    plan = _RepoDeletionPlan(
        target=GitHubRepoTarget(owner=OWNER, repo=REPO),
        open_pr_numbers=(17,),
        branch_keys=(),
        merged=False,
    )
    with pytest.raises(OnyxError) as exc_info:
        _execute_repo_deletion(_FakeDeleter(fail_on="close"), plan, skill_slug=SLUG)
    assert exc_info.value.error_code is OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED


def test_execute_branch_cleanup_failure_is_best_effort() -> None:
    plan = _RepoDeletionPlan(
        target=GitHubRepoTarget(owner=OWNER, repo=REPO),
        open_pr_numbers=(),
        branch_keys=(f"skilllayer/{SLUG}/{'a' * 64}",),
        merged=False,
    )
    # A branch-cleanup failure must NOT raise.
    _execute_repo_deletion(_FakeDeleter(fail_on="branch"), plan, skill_slug=SLUG)


def test_execute_reraises_onyx_error_from_deleter() -> None:
    class _OnyxRaiser(_FakeDeleter):
        def close_pull_request(self, number: int) -> None:  # noqa: ARG002
            raise OnyxError(OnyxErrorCode.BAD_GATEWAY, "mint failed")

    plan = _RepoDeletionPlan(
        target=GitHubRepoTarget(owner=OWNER, repo=REPO),
        open_pr_numbers=(17,),
        branch_keys=(),
        merged=False,
    )
    with pytest.raises(OnyxError) as exc_info:
        _execute_repo_deletion(_OnyxRaiser(), plan, skill_slug=SLUG)
    assert exc_info.value.error_code is OnyxErrorCode.BAD_GATEWAY


def test_plan_scopes_collection_to_primary_target() -> None:
    # rows[0] (newest) sets the target. Rows for a DIFFERENT repo must be skipped
    # entirely — their branches/merged-folder must not be collected against the
    # primary target's repo.
    rows = [
        _row(
            publish_state=GitHubPublishState.UPDATED.value,
            source_bundle_hash=HASH_A,
            pr_url=PR_URL,
        ),
        _row(
            publish_state=GitHubPublishState.PR_MERGED.value,
            source_bundle_hash=HASH_B,
            pr_url=None,
            owner="other",
            repo="OtherRepo",
        ),
    ]
    plan = _plan_repo_deletion(cast(list, rows))
    assert plan is not None
    assert plan.target == GitHubRepoTarget(owner=OWNER, repo=REPO)
    assert plan.open_pr_numbers == (17,)
    # The other-target row's merged folder / branch contribute nothing.
    assert plan.merged is False
    assert f"skilllayer/{SLUG}/{'a' * 64}" in plan.branch_keys
    assert f"skilllayer/{SLUG}/{'b' * 64}" not in plan.branch_keys
