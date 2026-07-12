# Phase 19 — UI Design Contract (Connect / Reconnect GitHub App)

**Created:** 2026-06-14
**Status:** Locked — transcribed from the APPROVED `/autoplan` Design Review (Phase 2; Litmus scored 0–10, all 8 findings D-F1…D-F8 resolved). NOT a fresh design pass — do NOT re-derive or re-litigate.
**Covers task:** T10 (Connect/Reconnect UI). **Requirement:** GHAPP-06.
**Source of truth:** design doc "# AUTOPLAN REVIEW" → "Phase 2 — Design Review".

## Guardrails (binding)

- **Action surface is admin-only.** Connect/Reconnect/repo-picker live on the NEW route **`/admin/skills/github`**, gated server-side by `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` (D-10/D-11). `/app/skills` is a main-app sidebar tab with NO role guard — a BASIC user reaches it, so it must NEVER host the Connect action (D-F1).
- **`/app/skills` is read-only status only:** show "Connected to `org/repo`" (or "Not connected") + a "Manage in admin" link to `/admin/skills/github`. No connect/disconnect/repo actions. Reviewer-only line preserved.
- **Brand-leakage guard MUST pass:** the Connect UI touches `src/sections/skilllayer/**` + `AppSidebar.tsx` (both in `PROTECTED_PATH_GLOBS`). Keep the action surface under `/admin/*`; run `cd web && npm run brand:leakage:check` as an acceptance gate (D-F7).
- **Icon:** add `SvgGithub` to **Opal** (`web/lib/opal/src/icons`) first — the legacy `web/src/components/icons/icons.tsx` is forbidden by `web/CLAUDE.md` (D-F6).

## Information hierarchy (D-F1)

`/admin/skills/github` is the single home for: connection status → Connect CTA (when disconnected) → repo picker (post-install) → Reconnect banner (on failure) → pre-redirect trust panel (modal/section before leaving for GitHub).

## Pre-redirect trust panel (D-F5 / X-F7 — trust arc)

Shown BEFORE redirecting the admin out to GitHub's install screen. Plain-language, one line per permission:

- **Contents (write):** "Create branches and commit skill files in the repo you choose."
- **Pull requests (write):** "Open and update draft pull requests for you to review."
- **Metadata (read):** "Read basic repo info to target the right repository."
- Revocability line: "You can revoke SkiLLLayer's access any time from your GitHub org's Installed Apps settings."
- Reviewer-only reassurance: "SkiLLLayer never merges or runs code — every skill lands as a draft PR you review and merge on GitHub. It never touches code outside the skills it authors."
- Primary button: "Continue to GitHub" → emits signed `state` and redirects.

## Repo picker — 0 / 1 / many cardinality (D-F4)

After callback captures `installation_id`, resolve granted repos:

- **0 granted:** CTA "Grant a repository on GitHub" → deep-link back to the installation's repo-access settings. No silent failure.
- **1 granted:** auto-select + confirm ("Skills will land in `org/repo`. Confirm.").
- **many granted:** single-select list; one repo per tenant for V1. **Re-selection is locked out of V1** (D-13 / scope fence) — once confirmed, show the chosen repo as read-only with a note that re-targeting ships later.

## Callback-outcome state table (D-F3 — full coverage, no bare 500s)

| Outcome                          | Trigger                                              | UI                                                                                                                                   |
| -------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Success                          | valid `state`, installation captured, ≥1 repo        | → repo picker (or auto-confirm)                                                                                                      |
| Abandoned                        | user backed out of GitHub install                    | return to `/admin/skills/github` showing "Not connected", Connect CTA re-armed                                                       |
| Wrong session / `state` mismatch | forged/expired/replayed `state`                      | error card "This connect link expired or didn't match your session. Start again." (maps to `_OAUTH_STATE_MISMATCH` → `CSRF_FAILURE`) |
| Wrong org                        | install completed under an unexpected account        | error card naming `TP_GITHUB_INSTALL_WRONG_ORG` with "Reinstall under <expected>" guidance                                           |
| No admin rights                  | installer lacked approval rights                     | `_NO_ADMIN_RIGHTS` card: "Ask a GitHub org admin to approve the install."                                                            |
| No repos granted                 | install approved, zero repos                         | `_NO_REPOS_GRANTED` → the 0-granted picker CTA                                                                                       |
| Pending org approval             | `setup_action=request` (org requires owner approval) | informational "Install requested — an org owner must approve. We'll connect once approved." (not an error)                           |

## Reconnect banner — `publish_state → {tier, title, body, action}` (D-F2 — CRITICAL)

"Reuse status states" is a no-op today: `status.ts` READINESS_META maps NONE of `app_uninstalled` / `permission_denied` / `repo_moved`, and `StatusPill` only handles `pr_merged`. Build a REAL banner spec (mirror `getCandidateBannerSpec`):

| publish_state             | tier    | title                           | body                                                   | action                                      |
| ------------------------- | ------- | ------------------------------- | ------------------------------------------------------ | ------------------------------------------- |
| `app_uninstalled`         | error   | "GitHub App access was revoked" | "SkiLLLayer can no longer open PRs in `org/repo`."     | "Reconnect GitHub" → `/admin/skills/github` |
| `permission_denied`       | error   | "Repository access changed"     | "The granted repo is no longer accessible to the App." | "Review repo access"                        |
| `repo_moved` / un-granted | warning | "Target repository unavailable" | "The configured repo was moved or un-granted."         | "Re-select repository"                      |

Surfaced on `/admin/skills/github`; a read-only mirror appears as status text on `/app/skills` (no action there).

## Accessibility (D-F8)

- Reuse the `CandidateBanner.tsx` role pattern: status banners use `role="status"`, error banners `role="alert"`.
- On callback return, move focus to the outcome heading; announce state changes via an `aria-live` region.
- Repo-picker list is keyboard-operable; the trust-panel permissions are a real list; all controls are real buttons/links (no div-clicks).

## Responsive (D-F1 hierarchy / D-F-responsive)

Admin-console width target (the existing admin settings column width). Desktop-first per DESIGN.md (mobile/tablet audit deferred until after the Swish pilot — see STATE.md Deferred Items).

## Acceptance (UI)

- Connect/repo-picker reachable ONLY under `/admin/skills/github` behind `FULL_ADMIN_PANEL_ACCESS`; a BASIC user hitting `/app/skills` sees status text only.
- All seven callback outcomes render a named, non-500 state.
- All three reconnect `publish_state`s render a real banner with a working action.
- `SvgGithub` resolves from Opal; no import from the forbidden legacy icons file.
- `cd web && npm run brand:leakage:check` passes.
