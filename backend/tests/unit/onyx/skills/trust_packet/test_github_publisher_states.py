from __future__ import annotations

import pytest

from onyx.skills.trust_packet.github_publisher import classify_github_publish_error
from onyx.skills.trust_packet.github_publisher import GitHubPublishState


@pytest.mark.parametrize(
    ("error_name", "expected_state", "expected_code"),
    [
        (
            "permission_denied",
            GitHubPublishState.PERMISSION_DENIED,
            "TP_GITHUB_PERMISSION_DENIED",
        ),
        (
            "app_uninstalled",
            GitHubPublishState.APP_UNINSTALLED,
            "TP_GITHUB_APP_UNINSTALLED",
        ),
        (
            "rate_limited",
            GitHubPublishState.RATE_LIMITED,
            "TP_GITHUB_RATE_LIMITED",
        ),
        (
            "branch_deleted",
            GitHubPublishState.BRANCH_DELETED,
            "TP_GITHUB_BRANCH_DELETED",
        ),
        (
            "repo_moved",
            GitHubPublishState.REPO_MOVED,
            "TP_GITHUB_REPO_MOVED",
        ),
        (
            "pr_inaccessible",
            GitHubPublishState.PR_INACCESSIBLE,
            "TP_GITHUB_PR_INACCESSIBLE",
        ),
        (
            "actions_disabled",
            GitHubPublishState.ACTIONS_DISABLED,
            "TP_GITHUB_ACTIONS_DISABLED",
        ),
        (
            "check_stale",
            GitHubPublishState.CHECK_STALE,
            "TP_GITHUB_CHECK_STALE",
        ),
    ],
)
def test_classify_github_publish_error(
    error_name: str,
    expected_state: GitHubPublishState,
    expected_code: str,
) -> None:
    result = classify_github_publish_error(
        error_name=error_name,
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        pr_url="https://github.com/swish/agent-skills/pull/17",
        head_sha="head-sha",
    )

    assert result.state == expected_state
    assert result.error_code == expected_code
    assert result.pr_url == "https://github.com/swish/agent-skills/pull/17"
    assert result.head_sha == "head-sha"


def test_unknown_github_publish_error_is_inaccessible() -> None:
    result = classify_github_publish_error(
        error_name="unexpected_not_found_shape",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        pr_url=None,
        head_sha=None,
    )

    assert result.state == GitHubPublishState.PR_INACCESSIBLE
    assert result.error_code == "TP_GITHUB_PR_INACCESSIBLE"
