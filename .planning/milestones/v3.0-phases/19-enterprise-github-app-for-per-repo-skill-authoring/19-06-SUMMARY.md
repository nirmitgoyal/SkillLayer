# Phase 19-06 — Admin GitHub Connect UI + Reconnect banner + read-only `/app/skills` status (SUMMARY)

Plan: `19-06-PLAN.md` · Superpowers plan:
`docs/superpowers/plans/2026-06-15-phase19-06-admin-connect-ui.md` ·
Requirements: D-10, D-11, D-F1…D-F8.

## What landed

### Task 0 — Backend `GET /trust-packet/github/status` (read-only)

- `backend/onyx/server/features/trust_packet/install_api.py` — added
  `current_user` import, `GitHubConnectStatusResponse` Pydantic model,
  `_github_connect_status()` helper (DB seam, raises nothing on the
  not-connected path), and `@router.get("/status")` gated on
  `current_user` (NOT FULL_ADMIN — D-10: `/app/skills` BASIC reviewer
  surface must read the status text). Action routes `/install` +
  `/callback` stay FULL_ADMIN.
- Tests: `backend/tests/unit/onyx/server/features/trust_packet/test_install_status_route.py`
  — 2 cases (not-connected, connected → "owner/repo"). PASS.
- `uv run ty check` clean on the touched file.
- Commit: `b99e7cbf5`.

### Task 1 — Frontend data layer + pure helpers

- `web/src/lib/trustPacket/githubConnect.ts` — API path constants,
  `useGitHubConnectStatus()` SWR hook (uses `errorHandlingFetcher` +
  `skipRetryOnAuthError`), `requestGitHubInstallRedirect()`,
  `submitGitHubCallback()`. Pure helpers:
  - `mapCallbackOutcome` — covers all 7 named outcomes (success,
    abandoned, state_mismatch, wrong_org, no_admin_rights,
    no_repos_granted, pending_org_approval) + `generic_error` fallback.
    NEVER returns a bare 500.
  - `resolveRepoPickerMode` — 0/1/many → grant/auto/select.
  - `getGitHubReconnectBannerSpec` — 3 publish_states
    (`app_uninstalled`, `permission_denied`, `repo_moved`).
- Tests: `web/src/lib/trustPacket/githubConnect.test.ts` — 15 cases.
  PASS.
- Commit: `b7a478bbd`.

### Task 2 — `GitHubReconnectBanner.tsx`

- `web/src/sections/skilllayer/GitHubReconnectBanner.tsx` — direct mirror
  of `CandidateBanner.tsx` (TIER_CLASS map, `role={tier === "error" ?
"alert" : "status"}`, Opal `Button` + `Text`, regular function
  component). Tier type imported from `githubConnect.ts`. Three
  publish_state names documented in the header for grep verifiability.
- Acceptance greps: `<button` = 0, `role` / `alert` / `status` / all
  three state names present.
- `brand:leakage:check` green.
- Commit: `711db0fbc`.

### Task 3 — `GitHubConnectPanel.tsx`

- `web/src/sections/skilllayer/GitHubConnectPanel.tsx` — admin Connect
  surface. `useSWR` status; "Connected to `org/repo`" with read-only
  V1 note "Re-targeting ships later."; Reconnect banner (when
  `publish_state` non-null); Connect CTA → pre-redirect trust panel
  with the three permissions (Contents write / Pull requests write /
  Metadata read) + revocability + reviewer-only lines + "Continue to
  GitHub" → `requestGitHubInstallRedirect()`. Callback handler reads
  `window.location.search`, resolves outcome via `submitGitHubCallback`,
  renders heading/body in an `aria-live="polite"` region with focus
  moved to a real `<h2 tabIndex={-1} ref={...}>` (Opal `Text` doesn't
  forward refs, so the heading wraps a `<Text as="span">`). The
  `no_repos_granted` outcome surfaces "Grant a repository on GitHub" as
  the deep-link CTA.
- Adapted from plan: Opal `Button` prop is `icon` (not `leftIcon`);
  `SettingsLayouts` uses named exports `Root` / `Header` / `Body`;
  `SettingsLayouts.Header` accepts `icon` / `title` / `description`
  props.
- Acceptance greps: `SvgGithub` ✓, `components/icons/icons` 0,
  "Continue to GitHub" ✓, "revoke" ✓, "Grant a repository" ✓,
  `<button` 0.
- Commit: `5ba9f8ae6`.

### Task 4 — Admin route shell

- `web/src/app/admin/skills/github/page.tsx` — thin Next.js page
  defaulting to `<GitHubConnectPanel />`. Panel is a client component;
  no `"use client"` needed at the page level.
- Commit: `2789cfc6a`.

### Task 5 — `AppSidebar.tsx` surgical edit (`/app/skills` status mirror)

- `web/src/sections/sidebar/AppSidebar.tsx` — added
  `useGitHubConnectStatus` import (and `next/link` `Link`), called the
  hook at the top of the component, replaced the
  `skilllayerSkillsButton` useMemo to render, under the Skills
  `SidebarTab` when the sidebar is not folded:
  - A read-only status line — `"Connected to {target_repo}"` (when
    connected) or `"Not connected"`.
  - A `<Link href="/admin/skills/github">` wrapping a
    "Manage in admin" `<Text>`.
- D-10 enforcement: NO Connect, NO "Continue to GitHub", NO
  disconnect/repo action. Grep confirms "Continue to GitHub" count is
  0; "Connect GitHub" count is 0.
- Used the file's existing legacy `Text` API
  (`@/refresh-components/texts/Text` — boolean flags `secondaryBody` /
  `secondaryAction` / `text03`) rather than introducing the Opal
  `Text`, to keep the edit narrow on a leakage-protected file.
- `brand:leakage:check` green (only pre-existing allowlisted "Onyx"
  references remain).
- Commit: `706164c4d`.

### Task 6 — Verification sweep

- `cd web && npm run types:check` — exit 0.
- `cd web && npm test -- githubConnect` — 15/15 pass.
- `cd web && npm run brand:leakage:check` — exit 0.
- `cd backend && uv run pytest tests/unit/onyx/server/features/trust_packet/test_install_status_route.py -xv`
  — 2/2 pass.
- `cd backend && uv run ty check onyx/server/features/trust_packet/install_api.py`
  — clean.
- `.github/scripts/check-pr-quality.sh` — exit 0; trailing-comma
  formatter sweep committed as `b0bcbea`.

## Decision-completeness concerns (carry-forward from plan header)

Two scope deltas vs. the upstream `19-06-PLAN.md`, captured up-front in
the Superpowers plan and surfaced as DONE_WITH_CONCERNS:

1. **Backend scope grew by one read-only route.** The task and
   `19-06-PLAN` describe the panel as reading from "the Plan-05 routes"
   but Plan-05 shipped `/install` + `/callback` and no status read.
   Added `GET /trust-packet/github/status` (Task 0), gated
   `current_user` (D-10 / D-11 boundary: status routes are
   reviewer-visible; action routes stay FULL_ADMIN).
2. **Callback is a server redirect-target, not an SWR source.** The
   admin page reads `state` / `installation_id` / `setup_action` from
   the URL on mount, then calls `GET /api/trust-packet/github/callback`
   with them. No new backend needed beyond Task 0.

## Human-verify checkpoint (Task 7) — deferred to QA stage

Plan task 7 is a `type="checkpoint:human-verify" gate="blocking"`
in-browser walkthrough (FULL_ADMIN connect flow + BASIC `/app/skills`
mirror + 0/1/many picker paths + the seven callback outcomes + the
three reconnect banner states). The agile-loop **QA stage** is the
correct surface for that gate — this implement stage does not bring up
the dev stack. Recording it as deferred here so the loop's QA stage
exercises the flows above and records "approved" or issues in the
resume signal.

V1 caveat for the QA stage: `publish_state` is always `null` from the
live status route (reconcile-on-use is V2-deferred), so the three
reconnect banner states need a temporary status stub or a component
story to exercise visually.

## Status

`DONE_WITH_CONCERNS` — implementation, tests, lint, types, leakage,
and PR-quality formatting all green; the two scope concerns above are
documented and surfaced in the plan header; human-verify is the QA
stage's responsibility.
