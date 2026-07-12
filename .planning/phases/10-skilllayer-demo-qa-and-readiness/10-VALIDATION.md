---
phase: 10
slug: skilllayer-demo-qa-and-readiness
status: ready
nyquist_compliant: true
wave_0_complete: true
created: 2026-05-27
---

# Phase 10 - Validation Strategy

> Per-phase validation contract for SkillLayer demo QA and readiness.

## Test Infrastructure

| Property | Value |
| --- | --- |
| **Framework** | Node static checks, Jest focused unit suites, Playwright browser smoke/visual matrix, manual readiness gate |
| **Config files** | `web/package.json`, `web/jest.config.js`, `web/playwright.config.ts` |
| **Static commands** | `cd web && npm run brand:assets:check && npm run brand:leakage:check && npm run types:check` |
| **Focused unit command** | `cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts` |
| **Browser smoke command** | `cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin` |
| **Visual matrix command** | `cd web && VISUAL_REGRESSION=true npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin` |
| **Artifact location** | `.planning/qa/skilllayer-brand/` |
| **Source-backed proof** | Branch, commit, dirty state, server URL, process/container provenance, current-checkout launch or rebuild evidence, and browser-observed SkillLayer title/favicon/theme evidence |
| **Confused-user values** | `yes`, `no`, `unclear`, `unavailable`; only `no` can pass when automated/source-backed evidence is green |

## Sampling Rate

- Before screenshots: verify the local server is healthy and source-backed for the current checked-out commit.
- After static/unit checks: save command summaries in the demo readiness report.
- After browser smoke: save trace/screenshot references or failure blocker.
- After visual matrix: save screenshot index and light/dark matrix result.
- Before readiness sign-off: record confused-user answer with reviewer name/role, evidence link, screenshot context, and accepted answer value.

## Per-Task Verification Map

| Task ID | Requirement | Correct Behavior | Test Type | Automated Command |
| --- | --- | --- | --- | --- |
| 10-01 | Preconditions and before artifact | Evidence is tied to the intended checkout with source-backed proof and existing leakage baseline is captured or referenced | shell + report | `git rev-parse --short HEAD && curl -I http://localhost:3000` plus report proof under `.planning/qa/skilllayer-brand/` |
| 10-02 | Static/unit QA | Asset drift, leakage, focused brand tests, and TypeScript pass or block with exact output | static + unit | `cd web && npm run brand:assets:check && npm run brand:leakage:check && npm run types:check && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts` |
| 10-03 | Browser smoke and visual matrix | Canonical demo path and required light/dark surfaces have screenshot evidence | e2e + visual | `cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin && VISUAL_REGRESSION=true npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin` |
| 10-04 | Demo kit and confused-user gate | Demo kit exists, before/after is indexed, reviewer/evidence context is recorded, and yes/unclear/unavailable blocks readiness | report + manual gate | Report file contains `Does this still feel like Onyx with SkillLayer on top?`, `Answer: yes/no/unclear/unavailable`, evidence link, and readiness decision |

## Manual-Only Verifications

| Behavior | Why Manual | Test Instructions |
| --- | --- | --- |
| Source-backed browser target | Screenshots from stale Docker/static output can look correct while not representing the checked-out source | Confirm branch/commit/dirty state, server URL, process/container provenance, current-checkout launch or rebuild evidence, and browser-observed source signals before accepting screenshots. |
| Confused-user answer | The acceptance criterion is perception from the user who noticed the issue | Ask the stakeholder who raised the concern, or a non-implementing product/design reviewer if unavailable, the exact question and record answer as `yes`, `no`, `unclear`, or `unavailable` with evidence link/screenshot context. Yes, unclear, unavailable, missing reviewer, or missing evidence link blocks readiness. |
| Screenshot quality | Automated screenshots can pass while visual hierarchy is weak | Review required screenshots for identity, readability, and absence of primary Onyx chrome. |
| Real generated-skill state | Fixture-backed screenshots may not represent live demo data | Prefer live `refund_eligibility` or newest generated skill; label fixture use if necessary. |

## Validation Sign-Off

- [x] Phase 10 has no product implementation tasks beyond QA/report/test artifacts.
- [x] Static, unit, browser, visual, artifact, and manual perception gates are explicit.
- [x] Local stack staleness or missing source-backed proof is treated as a blocker, not ignored.
