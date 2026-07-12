# Phase 09 PRD: SkillLayer Theme And Primary Chrome

## Source Inputs

- `AGENTS.md`
- `web/AGENTS.md`
- `.planning/PROJECT.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/08-skilllayer-brand-foundation/08-PLAN.md`
- `.planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md`
- Committed SkillLayer assets under `web/public/skilllayer/`

## Outcome

The default app shell, auth chrome, browser metadata, theme variables, and primary visible fallbacks render as SkillLayer instead of Onyx while preserving the existing light, dark, and system theme preferences and keeping trust-packet status colors semantically distinct.

## Issues to Address

- The first five seconds of the app still communicate Onyx through browser chrome, auth, sidebar/header, default logo, and fallback strings.
- A logo-only swap is insufficient; the full app needs a restrained SkillLayer theme layer that still supports dense review workflows.
- Brand green must not collapse readiness, blocker, stale, validation, pass, fail, needs-source, or draft status meanings.
- The implementation must reuse existing frontend systems rather than inventing a parallel theme system.
- Primary demo-visible `Onyx`, `Danswer`, `/onyx.ico`, default Onyx logo assets, and `Powered by Onyx` fallbacks need a concrete leakage boundary with explicit allowlist entries and screenshot review.

## Important Notes

- Use `web/src/app/css/skilllayer-theme.css` imported after `web/src/app/css/colors.css` so CSS variable overrides win naturally.
- Keep existing `light`, `dark`, and `system` theme preferences. Do not add a new user-facing theme enum for the first pass.
- Use the GStack palette direction as the starting contract: paper `#FAFAF7`, ink `#171A17`, graphite `#30352F`, layer green `#2F7D4F`, source cyan `#227C89`, proof amber `#B7791F`, and the existing danger family for destructive/validation-failed states.
- Use app-local SkillLayer mark/logotype components backed by `web/public/skilllayer/` for the first pass.
- Avoid gradients, gradient orbs, decorative blobs, Onyx-like octagon/shard geometry, decorative icon circles, and AI-looking sparkles.
- Keep evidence cards, tests, blockers, and status-heavy trust-packet surfaces calm and mostly neutral.

## Implementation Strategy

1. Import a SkillLayer CSS variable theme after `colors.css`, overriding primary, neutral, background tint, and app-shell variables while preserving semantic status tokens.
2. Update primary chrome surfaces to use SkillLayer defaults: auth/login, app sidebar/header, collapsed sidebar, app popup, default error/empty states, and admin theme preview.
3. Route logo rendering through the brand contract and app-local SkillLayer components, with fixed dimensions to avoid app-shell layout shift.
4. Move `Powered by Onyx` out of primary `Logo` chrome and keep it only in allowlisted technical disclosure contexts.
5. Replace customer-visible Onyx/Danswer fallbacks on the demo path without touching backend package names, migration history, or allowed technical docs.
6. Keep `/app/skills` and skill detail review-safe: status hierarchy and source/test/PR scanning must remain clearer, not louder.

## Acceptance Criteria

1. `/auth/login` defaults to `SkillLayer` title, SkillLayer favicon, and SkillLayer auth identity when enterprise settings are absent.
2. `/app` expanded and collapsed sidebar states show the SkillLayer mark/name by default.
3. `/app/skills` and `/app/skills/{skillSlug}` retain distinct semantic states for ready, blocked, stale, draft, validation failed, pass, fail, and needs source.
4. No primary demo-visible surface falls back to `Onyx`, `Danswer`, `/onyx.ico`, `SvgOnyxLogo`, `SvgOnyxLogoTyped`, or `Powered by Onyx` outside the leakage allowlist.
5. Enterprise custom logo/name settings continue to override SkillLayer defaults.
6. Light and dark modes both use the SkillLayer theme while preserving existing theme preference behavior.
7. Logo and logotype components have explicit dimensions and do not shift layout while assets load.
8. Leakage allowlist entries name path glob, token, context, and rationale; first-viewport product identity cannot be allowlisted.

## Tests

- Focused Jest coverage for brand defaults, `DynamicMetadata`, `Logo`, enterprise override precedence, and status token separation.
- TypeScript checks for the web app.
- A path-scoped leakage check for protected demo-visible surfaces and explicit allowlist entries for backend/package/deployment/migration/connector references, planning/docs/history references, negative or compatibility tests/fixtures, admin/about/deployment technical disclosures, and non-rendered compatibility exports.
- Playwright smoke for login title/favicon/logo, app shell expanded/collapsed, `/app/skills`, skill detail, and no primary Onyx chrome.
- Manual screenshot review for the protected demo path to confirm remaining Onyx/Danswer mentions are technical disclosures only.

## Non-goals

- Do not add a new marketing homepage or external website work.
- Do not change trust-packet generation, GitHub PR review, import, install, or runtime activation behavior.
- Do not make `/app/skills` an authoring, approval, import, or runtime-control surface.
- Do not replace every icon in Opal; keep action/navigation icons semantic.

---

**Addendum 2026-06-27:** Superseded by Slice A editorial re-skin. The app is now light-only (dark mode locked off at the `next-themes` provider via `forcedTheme="light"`); the original light/dark/system requirement no longer applies.
