# Phase 09: SkillLayer Theme And Primary Chrome - Research

**Researched:** 2026-05-27
**Domain:** SkillLayer CSS theme, primary chrome replacement, leakage scanner, and browser smoke verification
**Confidence:** HIGH

## Summary

Phase 09 should consume the Phase 08 brand contract/assets and make the primary demo path visibly SkillLayer. The implementation should reuse the app's existing token system and frontend architecture rather than creating a second theme mechanism. The biggest execution risk is over-broad replacement: the plan must distinguish forbidden primary demo chrome from allowed technical Onyx references.

The current codebase has clear implementation targets:

- `web/src/app/globals.css` imports `colors.css`; `skilllayer-theme.css` should be imported immediately after it.
- `web/src/providers/DynamicMetadata.tsx` and `web/src/app/layout.tsx` own title/favicon defaults.
- `web/src/refresh-components/Logo.tsx` owns default folded/full logo behavior and currently renders `Powered by Onyx`.
- Auth identity is reachable through `web/src/app/auth/login/LoginText.tsx` and `web/src/components/auth/AuthFlowContainer.tsx`.
- App shell identity is under `web/src/sections/sidebar/` and app popup components.
- Admin theme preview has a direct Onyx fallback in `web/src/app/ee/admin/theme/Preview.tsx`.
- Trust-packet status semantics live in `web/src/lib/trustPacket/status.ts` and must remain distinct from brand green.

## GStack Task Mapping

| GStack Task | Phase 09 Use |
| --- | --- |
| T2 Logo and assets | Use Phase 08 assets in primary chrome, fixed geometry, and app-local logo/logotype rendering. |
| T3 Theme | Add `skilllayer-theme.css`, import after `colors.css`, preserve light/dark/system preferences, and keep status token families semantic. |
| T4 Primary chrome leakage | Replace demo-visible Onyx fallbacks across auth, shell, popup, preview, and error states. |
| T5 Unit tests | Add focused coverage for brand defaults, metadata/logo variants, enterprise overrides, and status-token separation touched by Phase 09. |
| T6 Browser tests | Add Playwright brand smoke for title/favicon/logo/no-leakage on canonical demo surfaces. |
| T7 Static checks | Add path-scoped leakage check with explicit allowlist entries and manual screenshot review. |

T8 demo artifact belongs in Phase 10.

## Existing Code Patterns

### CSS Variable Theme

`web/src/app/globals.css` currently imports CSS files in a predictable order, with `colors.css` before other UI base files. `web/AGENTS.md` warns against broad Tailwind `dark:` modifiers because the app's CSS variable system already handles dark mode. The new theme should override variables through `:root` and `.dark` selectors in `skilllayer-theme.css`, not through per-component dark class churn.

### Logo and Metadata

`Logo.tsx` currently branches on `enterpriseSettings.use_custom_logo`, `logo_display_style`, and `application_name`. This branching should stay intact, but default assets should come from the Phase 08 brand contract. The visible `Powered by Onyx` line is a primary-demo leakage target unless moved to an allowlisted technical disclosure surface.

`DynamicMetadata.tsx` should already be SkillLayer-aware after Phase 08; Phase 09 should extend verification across browser smoke and auth/app shell surfaces.

### Trust-Packet Review Status

`web/src/lib/trustPacket/status.ts` maps readiness statuses to semantic classes:

- `status-error-*` for permission denied and validation failed.
- `status-warning-*` for needs-source/source-conflict/blocked.
- `status-info-*` for CI pending and generation in progress.
- neutral text/background for stale and draft.
- `status-success-*` for ready.

Planning implication: do not replace these with brand `theme-primary-*`. Add tests asserting representative statuses stay on separate token families.

## Recommended Plan Shape

### Wave 1: Theme and Logo/Chrome Foundations

- Add the CSS theme import and variable file.
- Apply logo/identity defaults in auth/app shell/popup/admin preview/error surfaces.
- Keep the work focused and use Phase 08 helpers.

### Wave 2: Leakage Scanner and Unit Coverage

- Add a path-scoped scanner with explicit forbidden tokens and allowlist entries that include path glob, token, context, and rationale.
- Add Jest tests for metadata/logo/enterprise override/status separation.

### Wave 3: Browser Smoke

- Add Playwright brand smoke using existing e2e fixture patterns.
- Assert title/favicon, login identity, expanded/collapsed app shell identity, `/app/skills`, skill detail, and no forbidden primary chrome.

## Leakage Allowlist Strategy

Forbidden on primary demo surfaces:

- `Onyx`
- `Danswer`
- `/onyx.ico`
- `logo.png`
- `logotype.png`
- `SvgOnyxLogo`
- `SvgOnyxLogoTyped`
- `Powered by Onyx`

Protected primary demo surfaces are browser title/favicon, `/auth/login`, `/app` expanded and collapsed shell, `/app/skills`, one skill detail, app popup, admin theme preview, primary error/empty states, and initialization loading states.

Allowed allowlist groups:

- backend package names
- deployment docs
- migration history
- admin/about technical disclosure copy
- external connector docs
- intentional compatibility tests
- Opal source exports that are not primary app chrome, until a future explicit Opal rename pass

Each allowlist entry should name a path glob, token, context, and rationale. The scanner should be path-scoped to demo-visible app surfaces rather than the entire repository. A whole-repo ban would block legitimate code and documentation.

First-viewport product identity cannot be allowlisted. `Onyx`/`Danswer` text in titles, favicons, logos, sidebars, auth copy, primary CTAs, or default loading/error identity is forbidden even if the surrounding file also contains allowed technical content.

## Risks And Mitigations

| Risk | Mitigation |
| --- | --- |
| Theme overrides break dark mode | Use CSS variables in `:root` and `.dark`; run visual smoke in both preferences where possible. |
| Brand green swallows status meaning | Unit test `getReadinessMeta` token families and avoid changing status classes to `theme-primary`. |
| Leakage scanner produces noisy false positives | Keep explicit allowlist entries and limit default scanning to protected demo-visible web paths. |
| Enterprise settings regress | Keep unit tests for custom application name, custom logo endpoint, and display-style variants. |
| Phase 09 tries to complete the demo evidence gate | Defer screenshot matrix, demo kit, and confused-user answer to Phase 10. |

## Verification Architecture

Automated:

- `cd web && npm run types:check`
- `cd web && npm run lint`
- `cd web && npm run brand:leakage:check`
- `cd web && npm test -- --runTestsByPath src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts`
- `cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin`

Manual sanity:

- Inspect login and app shell in a browser if the local stack is healthy.
- Review screenshots for protected demo surfaces and confirm any remaining Onyx text is technical disclosure, not first-viewport product identity.

## Research Complete

Phase 09 is ready to plan as the visible theme/chrome rollout, with demo-readiness evidence deferred to Phase 10.
