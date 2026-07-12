# Phase 10 QA Preconditions And Before-State Report

Date: 2026-05-29 17:35 IST

Task: 10-01 `Confirm QA preconditions and capture before-state evidence`

Readiness for this task: `DONE_WITH_CONCERNS`

## Summary

- Evidence capture branch: `main`
- Current review branch: `codex/skilllayer-demo-qa-readiness-ralph`
- Commit: `8a0659511`
- Dirty-state summary: pre-existing dirty task docs under `docs/ralph-loop/tasks/09-...` and `10-...`; this task added `.planning/qa/skilllayer-brand/`, `web/tests/e2e/skilllayer-brand-visual.spec.ts`, and visual snapshot artifacts.
- Branch alignment note: the accepted browser proof was captured while the checkout was named `main`, and the current Ralph review branch points at the same product commit `8a0659511`.
- Accepted source-backed browser target: `http://127.0.0.1:3100`
- Blocked as sole proof target: `http://localhost:3000`
- Before-side artifact used for Task 10-01: repo-local Phase 08 QA report and screenshots showing real Onyx leakage on `localhost:3000`

## Evidence Index

- Git/dirty-state log: [logs/git-branch-commit-dirty.txt](logs/git-branch-commit-dirty.txt)
- `localhost:3000` HTTP and health log: [logs/localhost-3000-http-and-health.txt](logs/localhost-3000-http-and-health.txt)
- Docker/container provenance for `localhost:3000`: [logs/docker-3000-provenance.txt](logs/docker-3000-provenance.txt)
- Current-checkout launch context for `127.0.0.1:3100`: [logs/source-backed-3100-launch-context.txt](logs/source-backed-3100-launch-context.txt)
- Current-checkout dev-server launch log: [logs/current-checkout-dev-server-3100.log](logs/current-checkout-dev-server-3100.log)
- Current-checkout process provenance for `127.0.0.1:3100`: [logs/dev-server-3100-process.txt](logs/dev-server-3100-process.txt)
- Self-contained historical before-side index: [historical-before/README.md](historical-before/README.md)
- Historical source attribution: [.gstack/qa-reports/qa-report-localhost-3000-2026-05-27.md](../../.gstack/qa-reports/qa-report-localhost-3000-2026-05-27.md)
- Current baseline observations on blocked target `3000`: [logs/current-baseline-browser-observations-3000.json](logs/current-baseline-browser-observations-3000.json)
- Browser observations on accepted source-backed target `3100`: [logs/source-backed-browser-observations-3100.json](logs/source-backed-browser-observations-3100.json)
- Theme/color signals on accepted source-backed target `3100`: [logs/source-backed-theme-signals-3100.json](logs/source-backed-theme-signals-3100.json)

## Target Status

### `http://localhost:3000`

Status: `BLOCKED_FOR_SOURCE_BACKED_PROOF`

- Health is green: `curl -I` returned `200 OK`, and `/api/health` returned `{\"success\":true,\"message\":\"ok\",\"data\":null}`.
- Browser-observed state currently shows SkillLayer identity, not Onyx leakage:
  - title: `SkillLayer`
  - favicon: `/skilllayer/skilllayer-favicon.ico`
  - login/auth copy: `Welcome to SkillLayer`
  - app shell/sidebar copy includes `Skills` and `SkillLayer 0.0.0-dev - Open Source AI Platform`
- Current baseline screenshots captured from this target:
  - [screenshots/current-baseline-login-auth-3000.png](screenshots/current-baseline-login-auth-3000.png)
  - [screenshots/current-baseline-app-shell-3000.png](screenshots/current-baseline-app-shell-3000.png)
  - [screenshots/current-baseline-skills-index-3000.png](screenshots/current-baseline-skills-index-3000.png)

Why this target is blocked as sole proof:

- The serving frontend is Docker/nginx-backed: `onyx-nginx-1` fronts `onyx-web_server-1`.
- `onyx-web_server-1` reports image `onyxdotapp/onyx-web-server:latest`.
- `docker inspect` showed no bind mounts for `onyx-web_server-1`.
- I did not find a rebuild log in this task tying that container image to checked-out commit `8a0659511`.

Conclusion:

- `localhost:3000` is acceptable as a current pre-readiness baseline capture.
- `localhost:3000` is not acceptable by itself as commit-tied source-backed proof for Phase 10 browser evidence.

### `http://127.0.0.1:3100`

Status: `SOURCE_BACKED_ACCEPTED`

- This target was launched directly from the checked-out `web/` directory at branch `main`, commit `8a0659511`; the current Ralph review branch points at the same product commit.
- Launch command: `cd web && npm run dev -- --hostname 127.0.0.1 --port 3100`
- Launch proof is recorded in [logs/source-backed-3100-launch-context.txt](logs/source-backed-3100-launch-context.txt) and [logs/current-checkout-dev-server-3100.log](logs/current-checkout-dev-server-3100.log).
- Process provenance is recorded in [logs/dev-server-3100-process.txt](logs/dev-server-3100-process.txt), showing `next-server (v16.2.6)` listening on `127.0.0.1:3100`.

Browser-observed SkillLayer identity from this accepted target:

- title: `SkillLayer`
- favicon: `/skilllayer/skilllayer-favicon.ico`
- login/auth copy: `Welcome to SkillLayer`
- screenshots show SkillLayer-first app-shell chrome and Skills navigation
- [logs/source-backed-theme-signals-3100.json](logs/source-backed-theme-signals-3100.json) only records page-level body/button colors plus title/favicon; it does not independently prove sidebar/header structure because those sampled fields were null

Accepted source-backed screenshots:

- [screenshots/source-backed-login-auth-3100.png](screenshots/source-backed-login-auth-3100.png)
- [screenshots/source-backed-app-shell-3100.png](screenshots/source-backed-app-shell-3100.png)
- [screenshots/source-backed-skills-index-3100.png](screenshots/source-backed-skills-index-3100.png)

Conclusion:

- `127.0.0.1:3100` satisfies the current-checkout dev-server proof requirement for this task.
- Phase 10 browser evidence may use `3100` as the accepted source-backed target.

## Before-Side Decision

Primary before-side evidence for Task 10-01 is self-contained in [historical-before/README.md](historical-before/README.md), which localizes the repo-local Phase 08 QA artifact set and preserves attribution back to the original `.gstack` files.

That Phase 08 report explicitly records the required Onyx leakage surfaces on `localhost:3000`:

- browser tab/title leakage: `Login page title remains Onyx`
- favicon leakage: `Login page favicon remains /onyx.ico`
- login/auth leakage: `Welcome to Onyx` and `New to Onyx?`
- sidebar/header/app-shell leakage: authenticated app shell shows the Onyx logo and `Onyx 0.0.0-dev - Open Source AI Platform`
- skills-page chrome leakage: the Skills page still sits inside the old Onyx app shell

Why this is the strongest defensible repair:

- The evidence lives inside this repo under `.gstack/qa-reports/`, not in an external tool or ephemeral browser session.
- The report is date-stamped, scoped to Phase 08, and includes direct screenshot paths for the leakage surfaces.
- It also documents the same stale-runtime pattern this repo has seen repeatedly: `localhost:3000` was stale while alternate-port source-backed checks reflected the newer source.

How this task uses it:

- The Phase 08 `.gstack` report is the real before-side reference for original Onyx leakage evidence.
- The local `historical-before/` folder is the reviewer-facing authoritative before-side package for this task.
- The fresh `localhost:3000` screenshots captured in this task are retained only as current baseline context, not as the primary before-side proof.
- The accepted current source-backed comparison side remains `127.0.0.1:3100` for commit `8a0659511`.

## Task 10-02 Static And Unit Readiness

Date: 2026-05-29 17:45 IST

Readiness for this task: `DONE_WITH_CONCERNS`

Verification command requested for this task:

```bash
cd web && npm run brand:assets:check && npm run brand:leakage:check && npm run types:check && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts
```

Recorded command results:

- `npm run brand:assets:check` -> `PASS`
  - Log: [logs/brand-assets-check.txt](logs/brand-assets-check.txt)
- `npm run brand:leakage:check` -> `PASS`
  - Log: [logs/brand-leakage-check.txt](logs/brand-leakage-check.txt)
  - Scanner summary: `SkillLayer brand leakage check passed across 58 protected files.`
  - Allowlist review notes source: [`web/scripts/check-skilllayer-leakage.mjs`](../../../web/scripts/check-skilllayer-leakage.mjs)
  - The raw log is the authoritative execution artifact. The README list below copies the full allowlisted reference set from that log for reviewer convenience.
  - Full allowlisted technical references recorded by the scanner:
    - `src/app/auth/impersonate/page.tsx:104 [onyx.app] technical-disclosure` -> The impersonation page discloses an internal administrator domain and is not rendered as default customer-facing brand chrome.
    - `src/lib/brand.ts:4 [Onyx] technical-disclosure` -> The technical disclosure constant preserves explicit substrate wording without restoring primary product chrome defaults.
    - `src/sections/sidebar/AppSidebar.tsx:211 [Onyx] implementation-reference` -> The build-mode comment references the legacy internal feature name only and is not rendered as first-viewport brand chrome.
    - `src/sections/sidebar/AppSidebar.tsx:213 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:216 [Onyx] implementation-reference` -> The build-mode comment references the legacy internal feature name only and is not rendered as first-viewport brand chrome.
    - `src/sections/sidebar/AppSidebar.tsx:217 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:240 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:251 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:500 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:505 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
    - `src/sections/sidebar/AppSidebar.tsx:574 [Onyx] compatibility-export` -> The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.
- `npm run types:check` -> `PASS`
  - Log: [logs/types-check.txt](logs/types-check.txt)
- `npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts` -> `PASS`
  - Log: [logs/focused-brand-jest.txt](logs/focused-brand-jest.txt)
  - Result: `4` suites passed, `52` tests passed
  - Coverage intent: brand helpers, dynamic metadata, logo rendering, and trust-packet status separation

Blockers:

- None. All Task 10-02 required static and focused unit commands existed and executed successfully in this run.

Task 10-02 non-blocking concern:

- The focused Jest run emitted a `ts-jest` deprecation warning for the legacy `isolatedModules` config path. The tests still passed, so this is not a readiness blocker for Task 10-02.

## Task 10-03 Browser Smoke And Visual Matrix

Date: 2026-05-29 18:05 IST
Updated: 2026-05-29 18:49 IST

Readiness for this task: `PASS`

Accepted source-backed browser target for all accepted browser evidence in this task: `http://127.0.0.1:3100`

Verification commands used for accepted source-backed evidence:

```bash
cd web && BASE_URL=http://127.0.0.1:3100 npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin
cd web && VISUAL_REGRESSION=true BASE_URL=http://127.0.0.1:3100 npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin --update-snapshots=all
cd web && VISUAL_REGRESSION=true BASE_URL=http://127.0.0.1:3100 npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin
```

Recorded command results:

- Source-backed smoke command -> `PASS`
  - Log: [logs/phase10-task10-03-smoke-playwright.txt](logs/phase10-task10-03-smoke-playwright.txt)
  - Result: `7` passed
  - Coverage confirmed: login title/favicon/identity, expanded app shell, collapsed app shell, `/app/skills`, one skill detail, and no forbidden primary Onyx chrome
- Initial visual snapshot bootstrap on accepted source-backed target -> `PARTIAL`
  - Log: [logs/phase10-task10-03-visual-bootstrap.txt](logs/phase10-task10-03-visual-bootstrap.txt)
  - Purpose: create the initial snapshot baselines required before the `VISUAL_REGRESSION=true` verification command could be rerun cleanly
  - Result: `6` passed, `2` skipped
- Initial visual verification command on accepted source-backed target -> `PARTIAL`
  - Log: [logs/phase10-task10-03-visual-verify.txt](logs/phase10-task10-03-visual-verify.txt)
  - Result: `6` passed, `2` skipped
  - Missing required matrix row at that point: admin theme preview light/dark
- EE-enabled source-backed visual verification command -> `PASS`
  - Log: [logs/phase10-task10-03-visual-verify-ee-enabled.txt](logs/phase10-task10-03-visual-verify-ee-enabled.txt)
  - Result: `8` passed
  - Coverage added: admin theme preview light/dark

Artifacts created for this task:

- New visual matrix spec: [web/tests/e2e/skilllayer-brand-visual.spec.ts](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts)
- Snapshot evidence: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots)
- Screenshot index: [screenshot-index.md](screenshot-index.md)

Screenshot evidence status:

- Live source-backed screenshots recorded:
  - login/auth light and dark
  - app shell expanded light and dark
  - app shell collapsed light and dark
  - admin add-connector light and dark
  - admin theme preview light and dark
  - empty/error `Chat not found` light and dark
- Fixture-backed screenshots recorded and labeled in [screenshot-index.md](screenshot-index.md):
  - `/app/skills` light and dark
  - skill detail ready light and dark
  - skill detail blocked light and dark
  - skill detail stale light and dark
Unblock note:

- The original run blocked because the accepted source-backed environment did not expose an EE-enabled `/admin/theme` route.
- The local API container was recreated with `ENABLE_PAID_ENTERPRISE_EDITION_FEATURES=true` and `LICENSE_ENFORCEMENT_ENABLED=false`, and the source-backed Next dev server was started on `127.0.0.1:3100` with matching EE flags.
- Runtime unblock details are recorded in [logs/phase10-task10-03-ee-route-unblock.txt](logs/phase10-task10-03-ee-route-unblock.txt).
- After that runtime fix, `/admin/theme` rendered the `Appearance` page and the visual matrix captured admin theme preview screenshots for light and dark mode.

Task 10-03 non-blocking concerns:

- The accepted browser evidence depends on `BASE_URL=http://127.0.0.1:3100` because `localhost:3000` remains blocked as sole source-backed proof.
- The visual matrix intentionally mixes live source-backed chrome with fixture-backed trust-packet reviewer states for deterministic ready/blocked/stale screenshots. The fixture-backed rows are explicitly labeled in [screenshot-index.md](screenshot-index.md).

## Task 10-04 Demo Kit And Confused-User Gate

Date: 2026-05-29 19:05 IST

Readiness for this task: `PASSED`

Readiness: PASSED

Task 10-04 artifact:

- Demo kit: [demo-kit.md](demo-kit.md)

Demo kit coverage included in this run:

- logo sheet linked from `web/public/skilllayer/`
- favicon preview asset and browser-proof link for the accepted source-backed target
- light/dark app shell screenshots
- trust-packet detail screenshots
- before/after identity leakage comparison
- two-line demo opener
- exact technical disclosure line
- command summary
- leakage allowlist note
- source-backed browser proof
- screenshot index

Confused-user gate record:

- Reviewer handoff target: original stakeholder who raised the concern, or a substitute non-implementing product/design reviewer if that stakeholder is unavailable
- Reviewer in this run: Nirmit
- Reviewer role in this run: project stakeholder; supplied the answer in the Codex thread
- Reviewer substitution status: original stakeholder response recorded; substitute reviewer not needed
- Date: 2026-05-29
- Evidence link: [demo-kit.md](demo-kit.md)
- Screenshot context: review the before/after comparison, favicon preview, light/dark app shell screenshots, trust-packet detail screenshots, and full [screenshot-index.md](screenshot-index.md) for commit `8a0659511` on `http://127.0.0.1:3100`
- Question: `Does this still feel like Onyx with SkillLayer on top?`
- Answer: no
- Notes: Answer recorded from the current Codex thread on 2026-05-29 after the reviewer packet was prepared.

Readiness decision:

- Task 10-04 is `PASSED` because the accepted answer value is `no`.
- A stakeholder reviewer answer is recorded.
- Static/unit/browser/visual/source-backed evidence from Tasks 10-01 through 10-03 is present, and the manual confused-user gate is now satisfied.
- Follow-up routing: requeue Ralph Phase 10 so the loop can continue from the unblocked evidence packet.

## Carry-Forward Phase Notes

- `localhost:3000` must remain blocked for green browser evidence unless a commit-tied rebuild log is captured for that exact runtime.
- Residual concern: the copied `historical-before/` package is self-contained for review, but the canonical original report still lives under `.gstack/qa-reports/` and is not labeled with a formal `accepted` marker. I am treating it as the strongest defensible historical before artifact because it is repo-local, date-scoped, and directly documents the required Onyx leakage surfaces.
- The stronger proof path for later Phase 10 work is to keep using `127.0.0.1:3100` or capture a new rebuild log that ties `localhost:3000` to the recorded commit.
- Phase 10 overall is unblocked from the confused-user gate because a real stakeholder answer is recorded with an evidence link; `localhost:3000` still remains non-authoritative for source-backed browser proof.
