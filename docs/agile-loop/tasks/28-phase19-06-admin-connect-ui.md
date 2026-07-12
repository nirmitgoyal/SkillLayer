---
status: done
title: Phase 19-06 — Admin /admin/skills/github Connect UI + Reconnect banner + read-only /app/skills status
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

Build the admin-only action surface for the Enterprise GitHub App at
`/admin/skills/github` and mirror a read-only status block on `/app/skills`.
The action surface is org-infrastructure and MUST live behind
FULL_ADMIN (enforced server-side by plan-05's routes); `/app/skills` is a
reviewer surface a BASIC user reaches, so it hosts status text + a
"Manage in admin" link only — NEVER the Connect action (D-10/D-11).

Three coordinated artifacts:

1. `web/src/sections/skilllayer/GitHubReconnectBanner.tsx` — regular
   function component mirroring `CandidateBanner.tsx`: props `{tier:
"warning"|"error"|"neutral", title, body, recoveryLabel?, onRecover?}`;
   `role={tier === "error" ? "alert" : "status"}` with TIER_CLASS tokens;
   Opal `<Text>` + `<Button prominence="secondary">`. A
   `getGitHubReconnectBannerSpec(publish_state)` mapping covers the three
   reconnect states from UI-SPEC: `app_uninstalled`, `permission_denied`,
   `repo_moved`.
2. `web/src/sections/skilllayer/GitHubConnectPanel.tsx` — useSWR-driven
   panel with: connection status ("Connected to {org/repo}" or "Not
   connected" + Connect CTA); a pre-redirect trust panel listing the
   three App permissions (Contents write / Pull requests write /
   Metadata read), the revocability line, the reviewer-only reassurance,
   and a primary "Continue to GitHub" button that hits
   `GET /api/trust-packet/github/install`; a repo picker covering
   0/1/many cardinality (0 → "Grant a repository on GitHub" deep-link
   CTA; 1 → auto-confirm; many → single-select; re-selection LOCKED for
   V1 — once confirmed, repo is read-only with a "re-targeting ships
   later" note); all seven named callback-outcome states from UI-SPEC
   (none a bare 500); the `GitHubReconnectBanner` for the
   `publish_state` reconnect cases; a11y per D-F8 (focus moves to
   outcome heading on callback return + aria-live region for
   announcements). `SvgGithub` comes from `@opal/icons` (added in plan 01) — the forbidden legacy `web/src/components/icons/icons.tsx` is
   NOT touched.
3. `web/src/app/admin/skills/github/page.tsx` — admin Next.js route shell
   (mirror `web/src/app/admin/agents/page.tsx`) rendering
   `<GitHubConnectPanel />` inside `SettingsLayouts`. And a surgical
   edit to `web/src/sections/sidebar/AppSidebar.tsx` to add the
   `/app/skills` read-only status: "Connected to {org/repo}" (or "Not
   connected") + a "Manage in admin" link to `/admin/skills/github` —
   NO connect/disconnect/repo action there.

Frontend ↔ backend calls go through `http://localhost:3000/api/...` per
the repo dev rule (never `:8080` directly).

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-06-PLAN.md`
  (three `<task>` blocks: two `type="auto"` + a final
  `type="checkpoint:human-verify" gate="blocking"` for an in-browser
  walkthrough. The agile-loop will likely BLOCK on the human-verify gate
  — that is expected, and the QA stage in the loop is the right surface
  for the gate; record the verification outcome in the resume signal).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-10 admin route + read-only `/app/skills`; D-11 FULL_ADMIN gating).
- UI spec: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-UI-SPEC.md`
  (D-F1 information hierarchy; D-F3 callback-outcome state table; D-F4
  repo picker 0/1/many; D-F5 pre-redirect trust panel; D-F2/D-F8
  Reconnect banner a11y).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (`GitHubReconnectBanner.tsx` props + TIER_CLASS section;
  `GitHubConnectPanel.tsx` section).
- Code anchors:
  - `web/src/sections/skilllayer/CandidateBanner.tsx` — exact
    role/live-region/TIER_CLASS pattern to mirror.
  - `web/src/app/admin/agents/page.tsx` — admin Next.js route shell
    pattern.
  - `web/src/sections/sidebar/AppSidebar.tsx` — the `/app/skills`
    mirror site; this file is in `PROTECTED_PATH_GLOBS` so the leakage
    guard fires.
  - `web/lib/opal/src/icons/github.tsx` + `index.ts` (plan-01 output —
    `SvgGithub` resolves from `@opal/icons`).
  - Backend routes (plan-05 output):
    `GET /trust-packet/github/install` and
    `GET /trust-packet/github/callback` — both gated FULL_ADMIN.
- Constraints: `web/CLAUDE.md` — Opal `Button`/`Text`/`Content` only; no
  raw `<button>`/`<div onClick>`; no `dark:` modifiers; regular function
  components, not arrow; `useSWR` for data; `SettingsLayouts` for admin
  pages; icons from `@opal/icons` ONLY. Brand-leakage guard:
  `cd web && npm run brand:leakage:check` per CLAUDE.md root.
- Suggested local check before claiming Done: spin the dev stack via
  `preview_start` (api_server, web; per the `use_preview_start` memo) and
  walk the three reconnect states + the seven callback outcomes from a
  FULL_ADMIN user, then re-walk `/app/skills` from a BASIC user.

## Done

- `web/src/sections/skilllayer/GitHubReconnectBanner.tsx` is a regular
  function component mirroring `CandidateBanner.tsx`; `role="alert"` for
  error tier and `role="status"` otherwise; renders all three reconnect
  states (`app_uninstalled`, `permission_denied`, `repo_moved`) with
  Opal-only primitives; no raw `<button>` (`grep -c "<button"` returns 0).
- `web/src/sections/skilllayer/GitHubConnectPanel.tsx` exists, uses
  `useSWR` for status, hits `GET /trust-packet/github/install` for the
  redirect, renders the pre-redirect trust panel (with the three
  permissions, the revocability line, the reviewer-only line, and the
  "Continue to GitHub" CTA), implements the 0/1/many repo picker with
  re-selection locked, renders the GitHubReconnectBanner for
  `publish_state` cases, and surfaces all seven UI-SPEC callback
  outcomes as named non-500 states. `SvgGithub` is imported from
  `@opal/icons`; the forbidden legacy icons file is NOT imported
  (`grep -c "components/icons/icons"` returns 0). Trust-panel copy
  present: `grep -q "Continue to GitHub"`, `grep -qi "revoke"`,
  `grep -qi "Grant a repository"`.
- `web/src/app/admin/skills/github/page.tsx` renders
  `<GitHubConnectPanel />` inside `SettingsLayouts`
  (`grep -q "GitHubConnectPanel"`).
- `web/src/sections/sidebar/AppSidebar.tsx` shows the `/app/skills`
  read-only status block + a `/admin/skills/github` link; NO
  "Continue to GitHub" or other connect action on `/app/skills`
  (`grep -ci "Continue to GitHub"` returns 0). The edit is surgical
  (leakage-protected surface).
- `cd web && npm run types:check` exits 0; `cd web && npm run lint`
  exits 0; `cd web && npm run brand:leakage:check` exits 0.
- The human-verify checkpoint (plan-06 task 3) is exercised through the
  dev stack: as a FULL_ADMIN user the Connect CTA and trust panel
  render under `/admin/skills/github`; as a BASIC user `/app/skills`
  shows status-only + the Manage-in-admin link; all 0/1/many picker
  paths render; all three reconnect-banner states render with the
  correct role-based a11y. The outcome is recorded in the resume
  signal ("approved" or issues).
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-06-SUMMARY.md`
  records what landed and the human-verify outcome.
