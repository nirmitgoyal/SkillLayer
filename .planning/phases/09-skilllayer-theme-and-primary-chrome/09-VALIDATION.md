---
phase: 9
slug: skilllayer-theme-and-primary-chrome
status: ready
nyquist_compliant: true
wave_0_complete: true
created: 2026-05-27
---

# Phase 09 - Validation Strategy

> Per-phase validation contract for SkillLayer theme and primary chrome execution.

## Test Infrastructure

| Property | Value |
| --- | --- |
| **Framework** | Jest for metadata/logo/status tests; Node script for leakage check; Playwright for browser smoke; TypeScript and oxlint for static checks |
| **Config files** | `web/jest.config.js`, `web/playwright.config.ts`, `web/tsconfig.types.json`, `web/package.json` |
| **Quick run command** | `cd web && npm run types:check && npm run lint` |
| **Focused unit command** | `cd web && npm test -- --runTestsByPath src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts` |
| **Leakage command** | `cd web && npm run brand:leakage:check` |
| **Browser smoke command** | `cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin` |
| **Theme preference smoke** | Covered in `web/tests/e2e/skilllayer-brand.spec.ts` with light, dark, and system token assertions |
| **Leakage evidence** | Scanner output plus manual screenshot review of protected demo surfaces |

## Sampling Rate

- After theme token work: run `npm run types:check`, source grep for `skilllayer-theme.css` import order, and source grep for `:root`, `.dark`, and `--theme-primary` in `skilllayer-theme.css`.
- After core primary chrome updates: run focused Jest tests for `Logo` and `DynamicMetadata`.
- After secondary fallback/admin/error updates: run TypeScript, then rely on task 09-05 leakage check once the scanner exists.
- After status-token updates or assertions: run `src/lib/trustPacket/status.test.ts`.
- Before phase verification: run typecheck, lint, leakage check, focused Jest, and Playwright brand smoke if `localhost:3000` is healthy.

## Per-Task Verification Map

| Task ID | Requirement | Correct Behavior | Test Type | Automated Command |
| --- | --- | --- | --- | --- |
| 09-01 | Theme variables | `skilllayer-theme.css` overrides existing variables after `colors.css` without new user-facing theme enum | static + types | `rg -n 'skilllayer-theme.css' web/src/app/globals.css && rg -n ':root|\\.dark|--theme-primary' web/src/app/css/skilllayer-theme.css && cd web && npm run types:check` |
| 09-02 | Core primary auth/app chrome | Auth, metadata, logo, expanded sidebar, and collapsed sidebar use SkillLayer identity while enterprise overrides win | unit + types | `cd web && npm test -- --runTestsByPath src/refresh-components/Logo.test.tsx src/providers/DynamicMetadata.test.tsx && npm run types:check` |
| 09-03 | Secondary fallback/admin/error chrome | App popup, admin preview, initialization loader, and primary error/empty fallback identity use SkillLayer or allowlisted technical disclosure | static | `cd web && npm run types:check` |
| 09-04 | Status semantics | Trust-packet statuses remain on distinct semantic token families | unit | `cd web && npm test -- --runTestsByPath src/lib/trustPacket/status.test.ts` |
| 09-05 | Browser smoke and theme preferences | Canonical demo surfaces show SkillLayer title/favicon/logo, no primary Onyx chrome, and light/dark/system preference token application; scanner allowlist entries have path glob, token, context, and rationale | e2e + static | `cd web && npm run brand:leakage:check && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin` |

## Manual-Only Verifications

| Behavior | Why Manual | Test Instructions |
| --- | --- | --- |
| Local browser first impression | Playwright smoke catches strings, but perception of first five seconds benefits from a quick live look | Open `/auth/login`, `/app`, `/app/skills`, and one skill detail; confirm the first visible identity is SkillLayer |
| Allowed technical disclosure | Leakage scanner needs human review when allowlist changes | Inspect allowlist entries and confirm each has path glob, token, context, and rationale; then review `/auth/login`, `/app`, `/app/skills`, one skill detail, app popup/admin preview, and error/loading screenshots for no first-viewport Onyx/Danswer identity |

## Validation Sign-Off

- [x] Phase 09 can be verified without Phase 10 screenshot matrix.
- [x] Leakage check, allowlist review, screenshot review, and status-token tests are explicit.
- [x] Browser smoke is included, but local stack health may be recorded as a blocker rather than ignored.
