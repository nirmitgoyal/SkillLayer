---
phase: 9
plan: 09-skilllayer-theme-and-primary-chrome
type: execute
wave: 1
depends_on:
  - 08-skilllayer-brand-foundation
files_modified:
  - web/src/app/globals.css
  - web/src/app/css/skilllayer-theme.css
  - web/src/lib/brand.ts
  - web/src/providers/DynamicMetadata.tsx
  - web/src/providers/DynamicMetadata.test.tsx
  - web/src/refresh-components/Logo.tsx
  - web/src/refresh-components/Logo.test.tsx
  - web/src/components/auth/AuthFlowContainer.tsx
  - web/src/app/auth/login/LoginText.tsx
  - web/src/sections/sidebar/AppSidebar.tsx
  - web/src/app/app/components/AppPopup.tsx
  - web/src/app/ee/admin/theme/Preview.tsx
  - web/src/components/errorPages/
  - web/src/lib/trustPacket/status.ts
  - web/src/lib/trustPacket/status.test.ts
  - web/scripts/check-skilllayer-leakage.mjs
  - web/tests/e2e/skilllayer-brand.spec.ts
  - web/package.json
revision: 1
autonomous: true
requirements:
  - Phase 09 AC 1: auth/login defaults to SkillLayer title, favicon, and auth identity without enterprise settings
  - Phase 09 AC 2: app expanded and collapsed sidebar states default to SkillLayer identity
  - Phase 09 AC 3: app skills and skill detail retain distinct semantic statuses
  - Phase 09 AC 4: demo-visible surfaces do not show Onyx/Danswer primary chrome outside the allowlist
  - Phase 09 AC 5: enterprise custom logo/name settings still override SkillLayer defaults
  - Phase 09 AC 6: light, dark, and system theme preferences continue to work without a new user-facing enum
  - Phase 09 AC 7: logo/logotype assets have fixed geometry and do not shift app-shell layout while loading
source_tasks:
  - T2
  - T3
  - T4
  - T5
  - T6
  - T7
---

# Phase 09 Plan: SkillLayer Theme And Primary Chrome

<objective>
Apply the SkillLayer theme and replace primary demo-visible Onyx/Danswer fallbacks across auth, app shell, logo, metadata, admin preview, error/empty states, and generated-skill review surfaces while preserving enterprise overrides and trust-packet status semantics.
</objective>

<must_haves>
- `skilllayer-theme.css` is imported after `colors.css`.
- Existing `light`, `dark`, and `system` preferences remain the only user-facing theme choices.
- `/auth/login` shows SkillLayer title, favicon, and auth identity when enterprise settings are absent.
- `/app` expanded and collapsed sidebar states show SkillLayer identity.
- `/app/skills` and `/app/skills/{skillSlug}` keep ready, blocked, stale, draft, validation failed, pass, fail, and needs-source meanings distinct.
- Demo-visible surfaces do not show `Onyx`, `Danswer`, `/onyx.ico`, `SvgOnyxLogo`, `SvgOnyxLogoTyped`, default Onyx logo assets, or `Powered by Onyx` outside the allowlist.
- Enterprise custom logo/name settings continue to override SkillLayer defaults.
- Logo and logotype rendering uses explicit geometry to avoid app-shell layout shift.
</must_haves>

<scope_fence>
## Non-Goals

- Do not change trust-packet generation, GitHub PR review, import, install, activation, sandbox push, or runtime behavior.
- Do not make `/app/skills` an authoring, approval, import, or runtime-control surface.
- Do not add a marketing homepage, external website, or deck assets.
- Do not replace every Opal icon or remove allowed technical Onyx disclosures.
- Do not complete the screenshot matrix, demo kit, or confused-user readiness gate; Phase 10 owns those.
</scope_fence>

<source_material>
## Committed Source Material

- `.planning/imports/skilllayer-theme-primary-chrome-prd.md` captures the approved brand direction, engineering review notes, and Phase 09 task mapping.
- `.planning/phases/08-skilllayer-brand-foundation/08-PLAN.md` and `.planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md` define the brand helper and asset prerequisites.
- `.planning/ROADMAP.md` records the Phase 09 scope, dependencies, and acceptance criteria.

This plan covers T2, T3, T4, T5, T6 smoke coverage, and T7. It intentionally defers T8 before/after demo artifact and confused-user check to Phase 10.
</source_material>

<leakage_allowlist>
## Leakage Allowlist Contract

The scanner must treat the canonical demo path as the protected set: browser title/favicon, `/auth/login`, `/app` expanded and collapsed shell, `/app/skills`, one skill detail, app popup, admin theme preview, primary error/empty states, and initialization loading states.

Forbidden tokens on those protected surfaces are `Onyx`, `Danswer`, `/onyx.ico`, `SvgOnyxLogo`, `SvgOnyxLogoTyped`, default Onyx logo asset filenames, and `Powered by Onyx`.

Allowed contexts must be explicit allowlist entries with path globs, token names, and rationale. Valid allowlist groups are:

- Backend, package, deployment, migration, and connector implementation references that are not rendered as first-viewport product identity.
- Planning/docs/history references outside runtime demo chrome.
- Test or fixture references whose assertion purpose is negative leakage coverage, compatibility, or before-state evidence.
- Admin/about/deployment technical disclosure copy that explains Onyx as infrastructure, only when it is not title, favicon, logo, sidebar/header, auth, primary CTA, or first visible fallback identity.
- Non-rendered compatibility exports or source identifiers that remain only because a broader rename is out of scope.

First-viewport or demo-visible `Onyx`/`Danswer` text outside those contexts is forbidden even if the file path also contains allowed technical content. Phase 09 passes only when `npm run brand:leakage:check` records scanner evidence and a manual browser screenshot review confirms remaining mentions are technical disclosures, not product identity.
</leakage_allowlist>

<threat_model>
## Theme And Chrome Threat Model

**Threat:** Brand color weakens trust-packet reviewer semantics by replacing warning/error/success/info statuses.
**Mitigation:** Keep `web/src/lib/trustPacket/status.ts` status classes on semantic token families and add tests proving representative statuses do not collapse into `theme-primary-*`.

**Threat:** Leakage scanner blocks legitimate Onyx technical references and causes broad churn.
**Mitigation:** Use the leakage allowlist contract above: path-scoped scanning of protected demo surfaces, explicit allowlist entries with rationale, scanner evidence, and manual screenshot review.

**Threat:** Enterprise white-label behavior regresses when primary chrome defaults change.
**Mitigation:** Preserve Phase 08 brand helper semantics and keep unit/browser assertions for custom application name and uploaded logo override paths.

**Threat:** The plan hides Onyx substrate claims rather than moving them out of first-impression chrome.
**Mitigation:** Allow technical disclosure copy in scoped surfaces while forbidding `Powered by Onyx` in the primary `Logo` block and canonical demo path.
</threat_model>

<tasks>
<task id="09-01" type="execute">
<title>Add the SkillLayer CSS variable theme</title>
<files>
- web/src/app/globals.css
- web/src/app/css/skilllayer-theme.css
</files>
<read_first>
- web/src/app/globals.css
- web/src/app/css/colors.css
- web/AGENTS.md
- .planning/imports/skilllayer-theme-primary-chrome-prd.md
- .planning/phases/08-skilllayer-brand-foundation/08-PLAN.md
</read_first>
<action>
Create `web/src/app/css/skilllayer-theme.css` and import it immediately after `web/src/app/css/colors.css` in `web/src/app/globals.css`. Override existing CSS variables for primary, neutral, background tint, app shell, and link/action accents using the GStack palette values `#FAFAF7`, `#171A17`, `#30352F`, `#2F7D4F`, `#227C89`, and `#B7791F`. Add both `:root` and `.dark` variable values through the existing token system. Do not add a new user-facing theme preference enum and do not introduce broad Tailwind `dark:` utility classes.
</action>
<acceptance_criteria>
- `web/src/app/css/skilllayer-theme.css` exists.
- `web/src/app/globals.css` imports `skilllayer-theme.css` after `colors.css`.
- The theme file overrides `--theme-primary-*` variables using SkillLayer brand values.
- The theme file includes dark-mode variable overrides through `.dark` or the existing selector pattern used by `colors.css`.
- No new user-facing theme enum or preference value is added.
- No broad component-level `dark:` Tailwind classes are introduced for this theme.
</acceptance_criteria>
<done>
- SkillLayer theme tokens load through the existing CSS variable pipeline.
- Existing theme preference behavior remains unchanged.
- Later chrome tasks can rely on brand token values without local color literals.
</done>
<verify>
rg -n 'skilllayer-theme.css' web/src/app/globals.css && rg -n ':root|\\.dark|--theme-primary' web/src/app/css/skilllayer-theme.css && cd web && npm run types:check
</verify>
</task>

<task id="09-02" type="execute">
<title>Replace primary logo, auth, and app shell identity</title>
<files>
- web/src/lib/brand.ts
- web/src/providers/DynamicMetadata.tsx
- web/src/refresh-components/Logo.tsx
- web/src/components/auth/AuthFlowContainer.tsx
- web/src/app/auth/login/LoginText.tsx
- web/src/sections/sidebar/AppSidebar.tsx
- web/src/refresh-components/Logo.test.tsx
- web/src/providers/DynamicMetadata.test.tsx
</files>
<read_first>
- web/src/lib/brand.ts
- web/src/providers/DynamicMetadata.tsx
- web/src/refresh-components/Logo.tsx
- web/src/components/auth/AuthFlowContainer.tsx
- web/src/app/auth/login/LoginText.tsx
- web/src/sections/sidebar/AppSidebar.tsx
- web/src/sections/sidebar/SidebarWrapper.tsx
- web/src/layouts/sidebar-layouts.tsx
</read_first>
<action>
Update the core first-impression chrome to consume Phase 08 brand helpers and SkillLayer assets. Auth/login default identity must render `SkillLayer`; expanded and collapsed app shell identity must use the SkillLayer mark/name by default; runtime metadata must continue to default to SkillLayer title/favicon; and `Logo` must no longer default to `SvgOnyxLogo`, `SvgOnyxLogoTyped`, or `Powered by Onyx` in primary app chrome. Preserve enterprise custom logo/name/display-style behavior and fixed logo geometry.
</action>
<acceptance_criteria>
- `/auth/login` default copy/identity path uses `SkillLayer` when enterprise settings are absent.
- `Logo` default folded and full states use SkillLayer assets/name rather than `SvgOnyxLogo` or `SvgOnyxLogoTyped`.
- `Logo` does not render `Powered by Onyx` in primary app chrome.
- `/app` expanded sidebar identity uses SkillLayer mark/name by default.
- `/app` collapsed sidebar identity uses the SkillLayer mark by default.
- Unit tests cover custom enterprise name/logo overrides after the chrome replacement.
</acceptance_criteria>
<done>
- Core first-impression chrome defaults to SkillLayer across metadata, auth, logo, and app shell.
- Enterprise overrides remain covered by tests.
- Secondary fallback/admin/error leakage remains explicitly owned by task 09-03.
</done>
<verify>
cd web && npm test -- --runTestsByPath src/refresh-components/Logo.test.tsx src/providers/DynamicMetadata.test.tsx && npm run types:check
</verify>
</task>

<task id="09-03" type="execute">
<title>Replace secondary demo-visible fallback and admin preview identity</title>
<files>
- web/src/app/app/components/AppPopup.tsx
- web/src/app/ee/admin/theme/Preview.tsx
- web/src/components/errorPages/
- web/src/components/OnyxInitializingLoader.tsx
- web/src/lib/brand.ts
- web/src/refresh-components/Logo.test.tsx
</files>
<read_first>
- web/src/app/app/components/AppPopup.tsx
- web/src/app/ee/admin/theme/Preview.tsx
- web/src/components/errorPages/ErrorPage.tsx
- web/src/components/errorPages/CloudErrorPage.tsx
- web/src/components/OnyxInitializingLoader.tsx
- web/src/lib/brand.ts
- web/src/refresh-components/Logo.tsx
- .planning/imports/skilllayer-theme-primary-chrome-prd.md
</read_first>
<action>
Replace secondary demo-visible Onyx/Danswer fallback identity in app popup, admin theme preview, initialization loader, and primary error/empty pages with SkillLayer defaults from the Phase 08 brand contract. Keep any Onyx substrate wording only where the surface is explicitly technical/admin/about-style disclosure, not first-impression product chrome. Preserve admin theme preview behavior for uploaded enterprise name/logo settings.
</action>
<acceptance_criteria>
- `web/src/app/app/components/AppPopup.tsx` no longer defaults to Onyx/Danswer primary identity.
- `web/src/app/ee/admin/theme/Preview.tsx` default preview identity is SkillLayer.
- Admin theme preview still reflects uploaded enterprise name/logo settings.
- `web/src/components/OnyxInitializingLoader.tsx` no longer falls back to `Onyx` for primary product identity.
- Primary error/empty fallback copy touched by this phase no longer says Onyx or Danswer unless it is an allowlisted technical disclosure.
- Any retained Onyx wording in these files is paired with a clear technical-disclosure rationale for the leakage allowlist.
</acceptance_criteria>
<done>
- Secondary demo-visible fallbacks no longer undermine the SkillLayer primary identity.
- Admin preview continues to prove enterprise override behavior.
- The leakage scanner can distinguish allowed technical disclosure from forbidden primary chrome.
</done>
<verify>
cd web && npm run types:check
</verify>
</task>

<task id="09-04" type="execute">
<title>Preserve trust-packet status semantics under the SkillLayer theme</title>
<files>
- web/src/lib/trustPacket/status.ts
- web/src/lib/trustPacket/status.test.ts
- web/src/sections/skilllayer/
</files>
<read_first>
- web/src/lib/trustPacket/status.ts
- web/src/lib/trustPacket/types.ts
- web/src/sections/skilllayer/SkilllayerReviewStatusHeader.tsx
- web/src/sections/skilllayer/SkilllayerSkillDetail.tsx
- web/tests/e2e/fixtures/trustPacket.ts
- .planning/imports/skilllayer-theme-primary-chrome-prd.md
</read_first>
<action>
Add or update focused tests proving trust-packet readiness and projection statuses keep separate semantic token families under the SkillLayer theme. Representative statuses must include ready, blocked, stale, draft, validation failed, pass/fail where represented, and needs-source. Do not replace these status classes with SkillLayer `theme-primary-*` classes. If any component-level styling is changed, keep evidence/test/blocker surfaces calm and neutral except for semantic status tokens.
</action>
<acceptance_criteria>
- `web/src/lib/trustPacket/status.test.ts` exists or is updated.
- Tests prove `ReadinessStatus.READY` uses success tokens.
- Tests prove blocked/needs-source statuses use warning tokens.
- Tests prove validation/permission failure statuses use error tokens.
- Tests prove stale/draft statuses remain neutral.
- No tested readiness status maps to only `theme-primary-*`.
- `/app/skills` remains read-only and no authoring/import/runtime controls are added.
</acceptance_criteria>
<done>
- Status-token separation is test-covered.
- SkillLayer brand color does not erase reviewer readiness/blocker/stale/validation meanings.
- The generated-skill reviewer surface remains a read-only projection surface.
</done>
<verify>
cd web && npm test -- --runTestsByPath src/lib/trustPacket/status.test.ts && npm run types:check
</verify>
</task>

<task id="09-05" type="execute">
<title>Add leakage scanner and Playwright brand smoke</title>
<files>
- web/scripts/check-skilllayer-leakage.mjs
- web/package.json
- web/tests/e2e/skilllayer-brand.spec.ts
- web/tests/e2e/fixtures/trustPacket.ts
</files>
<read_first>
- web/package.json
- web/playwright.config.ts
- web/tests/e2e/skilllayer-trust-packet.spec.ts
- web/tests/e2e/fixtures/trustPacket.ts
- web/tests/e2e/global-setup.ts
- .planning/imports/skilllayer-theme-primary-chrome-prd.md
- .planning/phases/09-skilllayer-theme-and-primary-chrome/09-VALIDATION.md
</read_first>
<action>
Add `web/scripts/check-skilllayer-leakage.mjs` plus `brand:leakage:check` package script. The scanner must fail on forbidden primary-demo references including `Onyx`, `Danswer`, `/onyx.ico`, `SvgOnyxLogo`, `SvgOnyxLogoTyped`, default Onyx logo asset filenames, and `Powered by Onyx` within protected demo-visible web paths. Include explicit allowlist entries only for the allowed path groups and contexts in the leakage allowlist contract, with a token, path glob, and rationale for each entry. Add `web/tests/e2e/skilllayer-brand.spec.ts` that uses the existing admin auth storage pattern and trust-packet fixtures to smoke the canonical demo path: title/favicon, login identity, expanded app shell, collapsed app shell, `/app/skills`, one skill detail, and absence of primary Onyx chrome.
Add explicit light/dark/system assertions in the same spec by setting the existing theme preference path or document theme class and asserting SkillLayer theme CSS variables are applied in light and dark states. Keep this as a smoke-level token assertion; the full screenshot matrix remains Phase 10.
</action>
<acceptance_criteria>
- `web/scripts/check-skilllayer-leakage.mjs` exists and has a documented allowlist.
- Each allowlist entry includes path glob, token, context, and rationale; broad first-viewport product chrome allowlists are not accepted.
- `web/package.json` has `brand:leakage:check`.
- `npm run brand:leakage:check` exits 0 after Phase 09 chrome changes.
- `web/tests/e2e/skilllayer-brand.spec.ts` asserts SkillLayer title and favicon.
- The Playwright spec asserts auth/login identity.
- The Playwright spec asserts expanded and collapsed app shell identity.
- The Playwright spec visits `/app/skills` and one skill detail using real or fixture-backed generated-skill state.
- The Playwright spec asserts forbidden primary Onyx/Danswer chrome is absent from the canonical demo path.
- Manual screenshot review of the protected demo path confirms remaining Onyx/Danswer mentions, if any, are technical disclosures only.
- The Playwright spec or an adjacent focused test asserts SkillLayer theme token application for light, dark, and system preference paths without adding a new user-facing theme enum.
- The spec does not add fake skill breadth or authoring/import/runtime controls.
</acceptance_criteria>
<done>
- Static leakage checking is executable and scoped.
- Browser smoke proves the first demo path defaults to SkillLayer identity.
- Remaining full visual evidence is ready for Phase 10 screenshot-matrix execution.
</done>
<verify>
cd web && npm run brand:leakage:check && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin
</verify>
</task>
</tasks>

<verification>
## Phase Verification

Run after all tasks:

```bash
cd web && npm run types:check
cd web && npm run lint
cd web && npm test -- --runTestsByPath src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts
cd web && npm run brand:leakage:check
cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin
rg -n 'skilllayer-theme.css' web/src/app/globals.css
```

If `localhost:3000` is unhealthy, record the exact Playwright/local-stack blocker and keep static/unit/leakage verification green or failing explicitly.
</verification>

<success_criteria>
- The first browser/auth/app-shell demo path defaults to SkillLayer identity.
- The SkillLayer CSS theme uses the existing token system and preserves light/dark/system preferences.
- Primary demo-visible Onyx/Danswer leakage is removed, or retained only under documented technical-disclosure allowlist entries with scanner and screenshot evidence.
- Generated-skill reviewer states remain semantically distinct and read-only.
- Phase 10 can focus on evidence capture and demo readiness rather than discovering basic chrome leakage.
</success_criteria>
