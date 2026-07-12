# Repo-aware skill deletion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a curator/admin deletes a skill from `/app/skills`, also delete its published PR / branch / merged folder from the GitHub `Skills` repo — GitHub-first, aborting the DB delete if GitHub deletion fails.

**Architecture:** The existing `DELETE /api/trust-packet/skills/{slug}` route gains a synchronous pre-step: it reads the slug's projection-cache rows, plans a repo deletion (close open PRs, delete the merged `{slug}/` folder on the default branch, best-effort delete leftover `skilllayer/{slug}/*` branches), executes it against GitHub using the same App-install-token auth as publish, and only on success runs the existing DB delete. Any hard GitHub failure raises `OnyxError(TRUST_PACKET_REPO_DELETE_FAILED)` and leaves the DB untouched. The deletion logic lives in a new Celery-free module `onyx/skills/trust_packet/github_delete.py` so the FastAPI request path never imports the Celery task module.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy, PyGithub; Next.js/React + Opal on the frontend.

## Global Constraints

- **Always raise `OnyxError`, never `HTTPException`.** Codes in `onyx/error_handling/error_codes.py`. Add the enum member before using it.
- **All DB queries live under `backend/onyx/db/`.** `server/`, `background/`, `skills/` call db helpers — no inline `session.query(...)`/`select(...)` outside `db/`.
- **Tenant comes from the session.** The route keeps `Depends(get_session)`; never add a `tenant_id` path/query param.
- **Strict types everywhere.** CI runs `basedpyright`/`ty` strict on touched files — annotate every function, param, and return.
- **Scoped tests only.** Run the trust_packet unit dirs for backend, jest for the one frontend file. Never the full suite.
- **GitHub App scope is fixed** at `contents:write`, `pull_requests:write`, `metadata:read` (see `github_auth.REQUIRED_APP_PERMISSIONS`). PR-close + branch-delete + file-delete all fall within it — do not request new scope.
- **Guardrail exception:** `/app/skills` is normally "reviewer-only, never a push surface". Committing a folder deletion to the Skills repo's default branch is a deliberate, user-requested exception scoped strictly to deletion — note it in the module docstring and at the call site.
- **Repo folder layout:** a skill's files live at `{skill_slug}/...` on the default branch (post-merge) and on branch `skilllayer/{skill_slug}/{sha256_hex}` (pre-merge). `publish_state == "pr_merged"` ⇒ folder is on the default branch; `created`/`updated` ⇒ open PR.
- **Branch key derivation:** use `derive_publish_branch_key(skill_slug=..., source_bundle_hash=...)` from `github_publisher` — never hand-build the string.
- **PR-URL safety:** validate any stored `pr_url` with `is_safe_github_pr_url(url, target)` from `github_publisher` before parsing a PR number from it.

---

### Task 1: Add the `TRUST_PACKET_REPO_DELETE_FAILED` error code

**Files:**
- Modify: `backend/onyx/error_handling/error_codes.py` (Server Errors 5xx block, near `BAD_GATEWAY` at line 92)

**Interfaces:**
- Produces: `OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED` (code string `"TRUST_PACKET_REPO_DELETE_FAILED"`, HTTP 502).

- [ ] **Step 1: Add the enum member**

In `error_codes.py`, in the `# Server Errors (5xx)` section, add after the `BAD_GATEWAY` line:

```python
    BAD_GATEWAY = ("BAD_GATEWAY", 502)
    TRUST_PACKET_REPO_DELETE_FAILED = ("TRUST_PACKET_REPO_DELETE_FAILED", 502)
```

- [ ] **Step 2: Verify it imports and resolves**

Run: `uv run python -c "from onyx.error_handling.error_codes import OnyxErrorCode as C; print(C.TRUST_PACKET_REPO_DELETE_FAILED.code, C.TRUST_PACKET_REPO_DELETE_FAILED.status_code)"`
Expected: `TRUST_PACKET_REPO_DELETE_FAILED 502`

- [ ] **Step 3: Commit**

```bash
git add backend/onyx/error_handling/error_codes.py
git commit -m "feat(trust-packet): add TRUST_PACKET_REPO_DELETE_FAILED error code"
```

---

### Task 2: DB helper — list all projection rows for a slug

**Files:**
- Modify: `backend/onyx/db/trust_packet_projection.py` (add a function next to `list_latest_projection_cache_entries`, ~line 220)

**Interfaces:**
- Consumes: `TrustPacketProjectionCache` (already imported in the file), `select` (already imported).
- Produces: `list_projection_cache_entries_for_skill(db_session: Session, skill_slug: str) -> list[TrustPacketProjectionCache]` — every cache row for the slug, newest-first.

- [ ] **Step 1: Add the query function**

Append to `trust_packet_projection.py` (after `list_latest_projection_cache_entries`):

```python
def list_projection_cache_entries_for_skill(
    db_session: Session,
    skill_slug: str,
) -> list[TrustPacketProjectionCache]:
    """Every projection-cache row for a skill slug, newest-first.

    Used by the repo-delete path to discover all PRs / branches / merged
    folders the slug ever published, across source bundles and runs.
    """
    stmt = (
        select(TrustPacketProjectionCache)
        .where(TrustPacketProjectionCache.skill_slug == skill_slug)
        .order_by(
            TrustPacketProjectionCache.last_refreshed_at.desc(),
            TrustPacketProjectionCache.updated_at.desc(),
            TrustPacketProjectionCache.id.desc(),
        )
    )
    return list(db_session.scalars(stmt).all())
```

- [ ] **Step 2: Verify it imports**

Run: `uv run python -c "from onyx.db.trust_packet_projection import list_projection_cache_entries_for_skill; print('ok')"`
Expected: `ok`

This is a plain ordered SELECT mirroring the proven `list_latest_projection_cache_entries`; its behavior is exercised end-to-end by the orchestration tests in Task 3 (which feed rows directly). No dedicated DB test (trivial query — YAGNI).

- [ ] **Step 3: Commit**

```bash
git add backend/onyx/db/trust_packet_projection.py
git commit -m "feat(trust-packet): add list_projection_cache_entries_for_skill db helper"
```

---

### Task 3: The repo-deletion module (`github_delete.py`)

This is the core. Build it TDD: planner + orchestrator are pure and unit-tested with a fake deleter; the concrete PyGithub deleter and the top-level entrypoint are thin wiring.

**Files:**
- Create: `backend/onyx/skills/trust_packet/github_delete.py`
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py`

**Interfaces:**
- Consumes:
  - `list_projection_cache_entries_for_skill(db_session, skill_slug) -> list[TrustPacketProjectionCache]` (Task 2)
  - `get_github_install(db_session) -> GitHubInstall | None` (`onyx.db.github_install`)
  - `mint_installation_token(*, app_pem: str, installation_id: int) -> str`, `GITHUB_APP_PRIVATE_KEY_ENV` (`onyx.skills.trust_packet.github_auth`)
  - `derive_publish_branch_key`, `is_safe_github_pr_url`, `GitHubPublishState`, `GitHubRepoTarget` (`onyx.skills.trust_packet.github_publisher`)
  - `OnyxError`, `OnyxErrorCode`
- Produces (consumed by Task 4):
  - `delete_skill_from_github(db_session: Session, *, skill_slug: str) -> None`
  - Internal (consumed only by the test): `SkillRepoDeleter` Protocol, `_RepoDeletionPlan`, `_plan_repo_deletion(rows) -> _RepoDeletionPlan | None`, `_execute_repo_deletion(deleter, plan, *, skill_slug) -> None`.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py`:

```python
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
        def close_pull_request(self, number: int) -> None:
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py -x`
Expected: FAIL — `ModuleNotFoundError: onyx.skills.trust_packet.github_delete`.

- [ ] **Step 3: Create the module**

Create `backend/onyx/skills/trust_packet/github_delete.py`:

```python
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
from typing import Protocol
from urllib.parse import urlparse

from github import Github
from github import UnknownObjectException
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
        stack = list(top) if isinstance(top, list) else [top]
        files = []
        while stack:
            item = stack.pop()
            if item.type == "dir":
                nested = repo.get_contents(item.path, ref=default_branch)
                stack.extend(nested if isinstance(nested, list) else [nested])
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
        return mint_installation_token(
            app_pem=app_pem, installation_id=installation_id
        )

    deleter = GitHubSkillFolderDeleter(token_fn=_token, target=plan.target)
    _execute_repo_deletion(deleter, plan, skill_slug=skill_slug)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py -v`
Expected: PASS (all 7 tests).

- [ ] **Step 5: Type-check the new files**

Run: `uv run ty check backend/onyx/skills/trust_packet/github_delete.py backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py`
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add backend/onyx/skills/trust_packet/github_delete.py backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py
git commit -m "feat(trust-packet): repo-deletion module for skill delete (plan/execute/PyGithub deleter)"
```

---

### Task 4: Wire the delete into the route (GitHub-first, abort on failure)

**Files:**
- Modify: `backend/onyx/server/features/trust_packet/api.py` — import + `delete_trust_packet_skill_route` (line 883)
- Test: `backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py` (update 2 existing delete tests, add 3)

**Interfaces:**
- Consumes: `delete_skill_from_github(db_session, *, skill_slug)` (Task 3).
- Produces: route behavior — calls `delete_skill_from_github` BEFORE `delete_trust_packet_skill`; aborts (no DB delete, no commit) if it raises.

- [ ] **Step 1: Update the two existing delete-route tests to stub the new pre-step, then add the new tests (failing)**

In `test_trust_packet_api.py`:

In `test_delete_route_commits_when_skill_state_is_removed`, add this monkeypatch **before** the existing `delete_trust_packet_skill` patch:

```python
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        lambda *_args, **_kwargs: None,
    )
```

Do the same in `test_delete_route_raises_not_found_when_no_skill_state_exists`.

Then append these new tests:

```python
def test_delete_route_calls_github_delete_before_db_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())
    calls: list[str] = []

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        lambda *_args, **_kwargs: calls.append("github"),
    )

    def _db_delete(*_args: object, **_kwargs: object) -> TrustPacketSkillDeleteResult:
        calls.append("db")
        return TrustPacketSkillDeleteResult(
            projection_cache_deleted=1,
            pilot_outcomes_deleted=0,
            generation_runs_deleted=0,
            candidates_reset=0,
        )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        _db_delete,
    )

    delete_trust_packet_skill_route(
        SKILL_SLUG,
        db_session=cast(Session, db_session),
        _=cast(User, object()),
    )

    assert calls == ["github", "db"]
    db_session.commit.assert_called_once_with()


def test_delete_route_aborts_db_delete_when_github_delete_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())
    db_delete = Mock()

    def _raise(*_args: object, **_kwargs: object) -> None:
        raise OnyxError(
            OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED,
            "Failed to delete the skill from the Skills repo. Please retry.",
        )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        _raise,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        db_delete,
    )

    with pytest.raises(OnyxError) as exc_info:
        delete_trust_packet_skill_route(
            SKILL_SLUG,
            db_session=cast(Session, db_session),
            _=cast(User, object()),
        )

    assert exc_info.value.error_code is OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED
    db_delete.assert_not_called()
    db_session.commit.assert_not_called()
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py -k delete -v`
Expected: the two new tests FAIL (`AttributeError: ... has no attribute 'delete_skill_from_github'` on the monkeypatch).

- [ ] **Step 3: Add the import**

In `api.py`, next to the existing `from onyx.db.trust_packet_skill import delete_trust_packet_skill` import, add:

```python
from onyx.skills.trust_packet.github_delete import delete_skill_from_github
```

- [ ] **Step 4: Call it in the route, before the DB delete**

Replace the body of `delete_trust_packet_skill_route` (line 883-892):

```python
@router.delete("/skills/{skill_slug}")
def delete_trust_packet_skill_route(
    skill_slug: str,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> None:
    # Remove the GitHub side FIRST (close PRs, delete the merged folder, clean
    # up branches). On failure this raises and the DB rows are left intact so
    # the reviewer can retry. Deliberate, user-requested exception to the
    # reviewer-only-surface guardrail, scoped to deletion. See github_delete.
    delete_skill_from_github(db_session, skill_slug=skill_slug)
    deleted = delete_trust_packet_skill(db_session, skill_slug=skill_slug)
    if not deleted.deleted_any:
        raise OnyxError(OnyxErrorCode.NOT_FOUND, "Trust packet skill not found")
    db_session.commit()
```

- [ ] **Step 5: Run the full delete-route test set to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py -k delete -v`
Expected: PASS (existing 3 + new 2 = all green).

- [ ] **Step 6: Type-check**

Run: `uv run ty check backend/onyx/server/features/trust_packet/api.py`
Expected: no errors.

- [ ] **Step 7: Commit**

```bash
git add backend/onyx/server/features/trust_packet/api.py backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py
git commit -m "feat(trust-packet): delete skill from Skills repo before DB delete (abort on failure)"
```

---

### Task 5: Frontend confirmation copy

The transient "deleting…" state and abort-error toast **already exist** (`deletingSkillSlug` in `SkilllayerSkillsPage.tsx`, `isDeleting` on the card, and `handleDeleteSkill`'s `catch → toast.error(trustPacketErrorDetail(...))`, which reads the backend `detail`). Only the confirmation copy needs to mention repo removal.

**Files:**
- Modify: `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx` (modal `description` line ~349, body copy line ~380-382)
- Test: `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx` (verify, no change expected)

**Interfaces:** none (copy only).

- [ ] **Step 1: Update the modal description**

In `SkilllayerSkillsPage.tsx`, change the `ConfirmationModalLayout` `description` prop:

```tsx
          description="This removes the trust-packet reviewer state and any published PR or merged folder for this skill from the Skills repo."
```

- [ ] **Step 2: Update the modal body copy**

Replace the body string (keep the `Delete {name} from /app/skills?` prefix — the jest test matches it via regex):

```tsx
          {`Delete ${skillSlugToDisplayName(
            pendingDeleteSkill.skill_slug,
          )} from /app/skills? This removes the generated trust-packet projections, reviewed-import evidence, and generation history from the reviewer surface, and deletes any open PR or already-merged skill folder from the GitHub Skills repo.`}
```

- [ ] **Step 3: Run the page tests to confirm nothing broke**

Run: `cd web && npx jest src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`
Expected: PASS — the delete-flow tests still match `/Delete \/refund_eligibility from \/app\/skills/` and `"/refund_eligibility deleted from Skills."`.

- [ ] **Step 4: Type-check + lint the changed file**

Run: `cd web && npm run types:check`
Expected: no new errors.

- [ ] **Step 5: Commit**

```bash
git add web/src/sections/skilllayer/SkilllayerSkillsPage.tsx
git commit -m "feat(trust-packet): warn that skill delete also removes the GitHub repo folder"
```

---

### Task 6: Final verification

**Files:** none (verification only).

- [ ] **Step 1: Run the touched backend unit dirs**

Run:
```bash
uv run pytest \
  backend/tests/unit/onyx/skills/trust_packet/test_github_delete.py \
  backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py -v
```
Expected: all PASS.

- [ ] **Step 2: Type-check all touched backend files**

Run:
```bash
uv run ty check \
  backend/onyx/error_handling/error_codes.py \
  backend/onyx/db/trust_packet_projection.py \
  backend/onyx/skills/trust_packet/github_delete.py \
  backend/onyx/server/features/trust_packet/api.py
```
Expected: no errors.

- [ ] **Step 3: Lint/format the diff**

Run: `uv run ruff check --fix backend && uv run ruff format backend`
Expected: clean (commit any formatting changes).

- [ ] **Step 4: Frontend brand-leakage guard (touched app-shell-adjacent file)**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 5: PR quality gate**

Run: `.github/scripts/check-pr-quality.sh`
Expected: PASS (commit any generated fixes).

---

## Self-Review

**Spec coverage:**
- Union handling (open PR / merged / unpublished) → `_plan_repo_deletion` (Task 3) + `_execute_repo_deletion`. ✓
- Best-effort `skilllayer/{slug}/*` branch cleanup → `_BRANCH_PUSHED_STATES` collection + best-effort loop in `_execute_repo_deletion`. ✓
- GitHub-first, abort-on-failure, DB untouched → route order in Task 4 + `test_delete_route_aborts_db_delete_when_github_delete_fails`. ✓
- Synchronous, reuse publish auth → `delete_skill_from_github` mints via `mint_installation_token`, called inline in the route. ✓
- `TRUST_PACKET_REPO_DELETE_FAILED` error code, no `HTTPException` → Task 1 + raised as `OnyxError`. ✓
- Idempotent (404 = success) → `UnknownObjectException` swallowed in `GitHubSkillFolderDeleter`. ✓
- Frontend copy + already-present deleting-state + error toast → Task 5 + note. ✓
- Guardrail-exception note → module docstring + route comment. ✓
- Scoped tests → Task 6 runs only the trust_packet dirs + one jest file. ✓

**Deviation from spec (intentional):** the deletion client lives in a new `onyx/skills/trust_packet/github_delete.py` rather than extending `_PyGitHubTrustPacketClient` in the Celery `tasks.py`. Rationale: the FastAPI request path must not import the Celery task module (heavy side-effect imports); the publish client is private to `tasks.py`. Same auth path, same `GitHubRepoTarget`/`GitHubPublishState` types.

**Placeholder scan:** none — every step has concrete code/commands.

**Type consistency:** `SkillRepoDeleter` Protocol methods (`close_pull_request(number:int)`, `delete_branch(branch_key:str)`, `delete_folder_on_default_branch(folder:str)`) match the `GitHubSkillFolderDeleter` impl and the `_FakeDeleter` test double. `_RepoDeletionPlan` fields (`target`, `open_pr_numbers: tuple[int,...]`, `branch_keys: tuple[str,...]`, `merged: bool`) are consistent across planner, executor, and tests. `delete_skill_from_github(db_session, *, skill_slug)` signature matches the route call and the api-test monkeypatch.
