# Phase 09: SkillLayer Theme And Primary Chrome - Context

**Gathered:** 2026-05-27
**Status:** Ready for planning
**Source:** PRD Express Path (`.planning/imports/skilllayer-theme-primary-chrome-prd.md`)

<domain>
## Phase Boundary

This phase applies the SkillLayer theme and replaces demo-visible primary Onyx/Danswer chrome across browser metadata, auth, app shell, logo fallbacks, core SkillLayer reviewer surfaces, admin theme preview, and error/empty states.

It depends on Phase 08 brand helpers and assets. It is independently reviewable when visible primary chrome defaults to SkillLayer, enterprise overrides still win, semantic trust-packet statuses remain distinct, and leakage checks/browser smoke prove the canonical demo path no longer exposes Onyx as the first product signal.
</domain>

<decisions>
## Implementation Decisions

### Theme system
- Add `web/src/app/css/skilllayer-theme.css` and import it after `web/src/app/css/colors.css`.
- Use CSS variable overrides for existing light/dark/system preferences; do not add a new user-facing theme enum.
- Start from the GStack palette: paper `#FAFAF7`, ink `#171A17`, graphite `#30352F`, layer green `#2F7D4F`, source cyan `#227C89`, proof amber `#B7791F`, and the existing danger family.
- Preserve semantic status-token families for ready, blocked, stale, draft, validation failed, pass, fail, and needs-source states. Do not collapse statuses into brand green.

### Primary chrome replacement
- `/auth/login` defaults to SkillLayer title, favicon, and auth identity when enterprise settings are absent.
- `/app` expanded and collapsed sidebar states default to SkillLayer identity.
- App-local SkillLayer mark/logotype components use explicit geometry and stable `/skilllayer/` assets from Phase 08.
- Primary demo-visible surfaces must not fall back to `Onyx`, `Danswer`, `/onyx.ico`, `SvgOnyxLogo`, `SvgOnyxLogoTyped`, default Onyx logo assets, or `Powered by Onyx` outside an explicit leakage allowlist.
- Enterprise custom logo/name settings continue to override SkillLayer defaults.

### Leakage allowlist boundary
- Protected surfaces are browser title/favicon, `/auth/login`, `/app` expanded/collapsed shell, `/app/skills`, one skill detail, app popup, admin theme preview, primary error/empty states, and initialization loading states.
- Allowed allowlist groups are backend/package/deployment/migration/connector implementation references; planning/docs/history references; negative or compatibility tests/fixtures; admin/about/deployment technical disclosures; and non-rendered compatibility exports.
- Allowed entries must include path glob, token, context, and rationale. First-viewport product identity, primary logo/title/sidebar/auth copy, and default fallbacks cannot be allowlisted.
- Phase 09 verification requires both scanner output and manual screenshot review of protected demo surfaces.

### Reviewer safety
- `/app/skills` and skill detail remain read-only review surfaces.
- Do not change trust-packet generation, GitHub PR review, import, install, activation, sandbox push, or runtime behavior.
- Keep evidence cards, tests, blockers, and status-heavy trust-packet surfaces calm and mostly neutral.

### the agent's Discretion
- The executor may sequence surfaces by implementation dependency, but the plan should require one focused leakage scanner and one Playwright brand smoke so visible defaults are proven in-browser.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before implementation.**

### Project and frontend rules
- `AGENTS.md` - project rules, strict typing, frontend test guidance, and planning constraints.
- `web/AGENTS.md` - Opal/refresh component usage, color-token rules, no broad `dark:` Tailwind modifiers, no external icon library for new icons, and absolute imports.

### Phase source material
- `.planning/imports/skilllayer-theme-primary-chrome-prd.md` - locked PRD and committed import of the approved brand direction, engineering review notes, and T2-T7 mapping.
- `.planning/phases/08-skilllayer-brand-foundation/08-PLAN.md` - Phase 08 brand contract/assets dependency.
- `.planning/phases/08-skilllayer-brand-foundation/08-CONTEXT.md` - locked brand decisions for defaults, assets, and enterprise precedence.
- `.planning/ROADMAP.md` - Phase 09 scope, non-goals, acceptance criteria, and dependencies.

### Existing implementation surfaces
- `web/src/app/globals.css` - import order for `colors.css` and new `skilllayer-theme.css`.
- `web/src/app/css/colors.css` - existing token definitions that SkillLayer overrides must follow.
- `web/src/lib/brand.ts` - expected Phase 08 brand contract.
- `web/src/providers/DynamicMetadata.tsx` - title/favicon defaults and enterprise overrides.
- `web/src/refresh-components/Logo.tsx` - default logo, folded logo, display style, and current `Powered by Onyx` primary chrome.
- `web/src/app/auth/login/LoginText.tsx` and `web/src/components/auth/AuthFlowContainer.tsx` - login/auth identity surfaces.
- `web/src/sections/sidebar/AppSidebar.tsx` and `web/src/sections/sidebar/SidebarWrapper.tsx` - app shell identity and folded sidebar behavior.
- `web/src/app/app/components/AppPopup.tsx` - primary app popup identity surface.
- `web/src/app/ee/admin/theme/Preview.tsx` - admin theme preview currently falls back to Onyx.
- `web/src/components/errorPages/` - primary error fallback surfaces.
- `web/src/lib/trustPacket/status.ts` and `web/src/sections/skilllayer/` - generated-skill review states and semantic status usage.
</canonical_refs>

<specifics>
## Specific Ideas

- Add `skilllayer-theme.css` immediately after `colors.css` in `globals.css` so overrides win through the existing cascade.
- Use CSS variables instead of Tailwind `dark:` classes. Keep light/dark/system preference machinery unchanged.
- Convert the app shell and auth chrome to use Phase 08 brand helpers and SkillLayer assets.
- Move `Powered by Onyx` out of primary `Logo` chrome; preserve a technical disclosure string only in allowlisted admin/about/docs-style contexts.
- Add a path-scoped leakage script such as `web/scripts/check-skilllayer-leakage.mjs` and package script `brand:leakage:check`.
- Leakage scanner should fail on forbidden primary-surface references and allow only entries matching the documented allowlist groups, with a path glob, token, context, and rationale.
- Add focused unit tests for status-token separation so readiness, blockers, stale, validation, pass, fail, draft, and needs-source retain different semantic classes.
- Add Playwright brand smoke for title/favicon, login identity, expanded/collapsed app shell, `/app/skills`, skill detail, and no primary Onyx chrome.
</specifics>

<deferred>
## Deferred Ideas

- Full visual screenshot matrix, before/after demo kit, and confused-user gate; Phase 10 owns these.
- Marketing homepage, external website, deck, or fake generated-skill catalog.
- Runtime trust-packet behavior, GitHub PR review behavior, import, activation, or sandbox push changes.
- Replacing every Opal icon or all technical Onyx references.
</deferred>

---

*Phase: 09-skilllayer-theme-and-primary-chrome*
*Context gathered: 2026-05-27 via PRD Express Path*
