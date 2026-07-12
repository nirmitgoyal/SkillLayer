# Repo-aware skill deletion

**Date:** 2026-06-24
**Status:** Approved (design)

## Problem

Deleting a skill from the `/app/skills` reviewer UI currently runs a DB-only
delete: `DELETE /api/trust-packet/skills/{slug}` wipes projection cache, pilot
outcomes, and generation runs, and resets non-dismissed candidates back to
`DETECTED`. It does **not** touch GitHub. So a skill that is already `READY`
(open PR, CI passed) or whose folder has been merged into the `Skills` repo
leaves an orphaned PR / branch / folder behind after the reviewer deletes it.

**Goal:** deleting such a skill from the UI must also delete it directly from
the `Skills` repo.

## Current state (as-found)

- **Route:** `backend/onyx/server/features/trust_packet/api.py:883` —
  `DELETE /skills/{skill_slug}`, `Depends(current_curator_or_admin_user)`,
  calls `delete_trust_packet_skill(db_session, skill_slug=...)`, commits if
  `deleted.deleted_any`, else raises `NOT_FOUND`.
- **DB delete:** `backend/onyx/db/trust_packet_skill.py:39` — deletes
  projections / pilot outcomes / generation runs for the slug, resets
  candidates to `DETECTED`. No GitHub interaction.
- **Repo folder layout:** every artifact is published at `{skill_slug}/...`
  (e.g. `refund_eligibility/SKILL.md`). Pre-merge those files live on branch
  `skilllayer/{slug}/{sha256_first_64}` with an open PR; post-merge they live
  at `{slug}/` on the default branch.
- **State semantics:** `ReadinessStatus.READY` = open PR + CI passed, **not
  merged**. `TrustPacketProjectionCache.publish_state == "pr_merged"` is the
  signal that the folder is actually on the default branch.
- **Auth:** GitHub App install token via
  `backend/onyx/skills/trust_packet/github_auth.py:mint_installation_token`,
  target resolved from the tenant's `GitHubInstall` row
  (`backend/onyx/db/github_install.py`). PR URL / head SHA / target owner+repo
  / publish_state are stored in `trust_packet_projection_cache`
  (`backend/onyx/db/models.py:1157`).
- **No GitHub delete helper exists.** `TrustPacketGitHubClient` (Protocol) and
  its only impl `_PyGitHubTrustPacketClient`
  (`backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py:107`)
  expose create/update only — no close-PR, delete-branch, or delete-file.

## Behavior

`DELETE /api/trust-packet/skills/{slug}` becomes GitHub-aware. It removes the
repo side **first**, then (only on success) runs the existing DB delete. The
three repo states are handled as a **union** — no either/or special-casing, so
a skill that is both merged and has a newer open PR is fully cleaned:

| Repo state                                       | Action                                                                                       |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| Never published (no `pr_url`)                    | None — DB-only delete, as today                                                              |
| Open PR, not merged                              | Close PR + delete its head branch (read `pr.head.ref` off the PR object — no hash recompute) |
| Merged to default (`publish_state == pr_merged`) | Delete every file under `{slug}/` on the default branch via direct commits                   |
| (always)                                         | Best-effort: delete any leftover `skilllayer/{slug}/*` branches                              |

Every GitHub op is **idempotent** — a `404` (already gone) counts as success.
Retries and partial reruns are therefore safe.

## Order & failure handling

1. Resolve the tenant's `GitHubInstall` row → mint an install token
   (`mint_installation_token`, same path as publish).
2. Run the GitHub deletion.
3. **On GitHub failure → abort:** raise `OnyxError`
   (`TRUST_PACKET_REPO_DELETE_FAILED`), leave the DB untouched. The
   `pr_url` / `github_target_owner` / `github_target_repo` survive in
   `trust_packet_projection_cache`, so a retry knows exactly what to delete.
4. **On GitHub success →** run the existing
   `delete_trust_packet_skill` + commit. Preserve the existing `NOT_FOUND`
   behavior when nothing was deleted.

The operation is **synchronous** (not Celery): the abort-on-failure contract
requires knowing the GitHub result before responding. ~2–10 API calls — fine
for a reviewer-initiated admin action; this is not a hot path. The repo-delete
runs before the DB delete so a GitHub failure never leaves a half-deleted
state.

## Components

### Backend

- **`TrustPacketGitHubClient` Protocol + `_PyGitHubTrustPacketClient`**
  (`tasks.py:107`): add two methods.
  - `close_pr_and_delete_branch(pr_number)` — `repo.get_pull(n)`, read
    `head.ref`, `pr.edit(state="closed")`, `repo.get_git_ref("heads/{ref}").delete()`.
    Swallow `404`.
  - `delete_folder_on_default_branch(slug)` — `repo.get_contents(slug, ref=default)`
    recursively, `repo.delete_file(path, msg, sha, branch=default)` per file.
    Swallow `404`.
    `// ponytail: file-by-file delete (N commits); upgrade to a single-commit
git-tree API if skill folders grow large.`
  - Branch cleanup helper: list refs matching `heads/skilllayer/{slug}/`,
    delete each (best-effort, ignore failures).
- **New service fn** in `backend/onyx/skills/trust_packet/`:
  `delete_skill_from_github(slug)` — reads the slug's projection rows, gathers
  distinct (owner, repo), open-PR numbers (rows not merged/closed), and the
  merged flag (any row `publish_state == pr_merged`); falls back to
  `GitHubInstall` for owner/repo when absent; builds the client; executes
  close-PR / folder-delete / branch-cleanup; raises on hard failure.
- **Route** (`api.py:883`): call `delete_skill_from_github(slug)` before
  `delete_trust_packet_skill`. Tenant scoping unchanged (`Depends(get_session)`).
- **Error code:** add `TRUST_PACKET_REPO_DELETE_FAILED` to
  `backend/onyx/error_handling/error_codes.py` (per CLAUDE.md — never
  `HTTPException`).

Not an LLM call — no `LLMFlow` span needed.

### Frontend

- **Confirmation copy** (`web/src/sections/skilllayer/SkilllayerSkillsPage.tsx:380`):
  extend the warning to state that, when the skill is published, deletion also
  removes its PR / merged folder from the `Skills` repo.
- **Transient "deleting…" state:** add a `deletingSlug` state; while the
  (now slower) `DELETE` is in flight, the card shows a disabled "deleting…"
  affordance. Clear on success or error.
- **Error surfacing:** propagate `error_code` / `detail` from
  `deleteTrustPacketSkill` (`web/src/lib/trustPacket/svc.ts:79`) and show a
  toast on the abort case so the reviewer can retry. The card returns to its
  normal state on error (it was not deleted).

## Guardrail exception

CLAUDE.md designates `/app/skills` as a "reviewer surface only — never an
approval, import, runtime activation, sandbox push, or execution surface."
Committing a folder deletion to the `Skills` repo's default branch is a write
to the repo. This is a **deliberate, user-requested exception** to that rule,
scoped strictly to deletion (never creation/approval/runtime). It is noted
here and in a code comment at the deletion call site rather than crossed
silently.

## Testing (scoped)

Backend unit tests with a fake `TrustPacketGitHubClient` that records calls:

- Open-PR-not-merged → closes PR + deletes its branch, then DB delete runs.
- Merged → deletes all `{slug}/` files on default, then DB delete runs.
- Never-published → no GitHub calls, DB delete runs as today.
- GitHub raises → DB delete does **not** run; route returns
  `TRUST_PACKET_REPO_DELETE_FAILED`.
- `404` from GitHub → treated as success (idempotent), DB delete runs.
- Best-effort branch cleanup failure → does not abort the delete.

Run only the trust_packet unit dir (per the scoped-tests rule), not the full
suite.

## Out of scope

- Single-commit git-tree folder deletion (file-by-file is sufficient for
  current folder sizes; noted as the upgrade path).
- Async/Celery deletion (would break the abort-on-failure contract).
- Any change to the publish/PR-open flow.
