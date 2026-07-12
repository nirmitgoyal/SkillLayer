---
phase: 7
slug: admin-panel-ui-restriction
status: verified
nyquist_compliant: true
wave_0_complete: true
created: 2026-05-26
---

# Phase 7 - Validation Strategy

> Per-phase validation contract for admin sidebar UI restriction execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Playwright `@playwright/test` for rendered sidebar behavior; TypeScript and oxlint for static checks |
| **Config file** | `web/playwright.config.ts`, `web/tsconfig.types.json`, `web/package.json` |
| **Quick run command** | `cd web && npm run types:check && npm run lint` |
| **Source gate command** | `rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx && rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts` |
| **Full suite command** | `rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx && rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts && cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin` |
| **Estimated runtime** | ~90-180 seconds when `localhost:3000` is healthy |

---

## Sampling Rate

- **After every task commit:** Run `cd web && npm run types:check`.
- **After every plan wave:** Run `cd web && npm run types:check && npm run lint`.
- **Before browser verification:** Run the source gate command; if either `rg` fails, the phase is incomplete regardless of screenshots or test-file presence.
- **Before `$gsd-verify-work`:** Focused sidebar Playwright and `admin_pages.spec.ts` must be green, or the local-stack blocker must be recorded with exact command output.
- **Max feedback latency:** 180 seconds for static checks; Playwright depends on local stack health.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 07-01 | 07 | 1 | ADMIN-UI-01 through ADMIN-UI-05 | UI-01 / UI-02 / UI-03 / UI-04 / UI-05 | Focused E2E spec encodes final sidebar behavior and direct-route non-auth behavior | static | `cd web && npm run types:check` | Present | passed |
| 07-02 | 07 | 1 | ADMIN-UI-01, ADMIN-UI-03 | UI-01 / UI-03 | Allowlist filters before enabled/disabled grouping | static + e2e | `cd web && npm run types:check && npm run lint` | Existing infra | passed |
| 07-02 | 07 | 1 | ADMIN-UI-01, ADMIN-UI-03 | UI-01 / UI-03 | Correct source file owns the allowlist; `AppSidebar.tsx` changes do not count | source gate | `rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx` | Existing infra | passed |
| 07-03 | 07 | 1 | ADMIN-UI-04 | UI-04 | Route metadata has requested visible users label | source gate | `rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts` | Existing infra | passed |
| 07-04 | 07 | 1 | ADMIN-UI-01 | UI-01 | Sidebar href set is exactly the six allowed routes | e2e | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | Present | passed |
| 07-04 | 07 | 1 | ADMIN-UI-02 | UI-02 | Allowed routes remain in their existing section groups, including the unlabeled top section | e2e | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | Present | passed |
| 07-04 | 07 | 1 | ADMIN-UI-03 | UI-03 | Hidden routes are absent from enabled and disabled groups | e2e | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | Present | passed |
| 07-04 | 07 | 1 | ADMIN-UI-04 | UI-04 | Users sidebar link displays `Users & Requests` | e2e | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | Present | passed |
| 07-04 | 07 | 1 | ADMIN-UI-05 | UI-05 | Direct hidden-route access remains governed by existing admin auth | e2e | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | Present | passed |
| 07-04 | 07 | 1 | ADMIN-UI-01 through ADMIN-UI-05 | all | No route-auth changes and no broad admin regression | e2e smoke | `cd web && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin` | Existing | passed |

---

## Wave 0 Requirements

- [x] `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts` - focused coverage for ADMIN-UI-01 through ADMIN-UI-05.
- [x] Local `localhost:3000` health - required for Playwright. If it returns `502 Bad Gateway`, record the environment blocker and do not mark browser verification green.
- [x] Source gate - `ALLOWED_ADMIN_SIDEBAR_PATHS` must exist in `AdminSidebar.tsx`, and `ADMIN_ROUTES.USERS.sidebarLabel` must be `Users & Requests`.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Local-stack health blocker triage | ADMIN-UI-01 through ADMIN-UI-05 | Playwright needs a healthy app server and research observed `localhost:3000` returning 502 | Open `/admin/configuration/language-models` after stack refresh and confirm the six sidebar links render before rerunning Playwright |
| Screenshot/browser sanity check | ADMIN-UI-01 through ADMIN-UI-04 | A previous execution left all hidden tabs visible despite the focused test file existing | Inspect the default admin sidebar and confirm `Web Search`, `Image Generation`, `Voice`, `Code Interpreter`, `Agents`, `MCP Actions`, `OpenAPI Actions`, `Document Sets`, `Service Accounts`, `Slack Integration`, and `Discord Integration` are absent |

---

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies.
- [x] Sampling continuity: no 3 consecutive tasks without automated verify.
- [x] Wave 0 covers all missing test references.
- [x] No watch-mode flags.
- [x] Feedback latency target is documented.
- [x] `nyquist_compliant: true` set in frontmatter.

**Approval:** passed on 2026-05-26
