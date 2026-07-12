# Phase 08: SkillLayer Brand Foundation - Context

**Gathered:** 2026-05-27
**Status:** Ready for planning
**Source:** PRD Express Path (`.planning/imports/skilllayer-brand-foundation-prd.md`)

<domain>
## Phase Boundary

This phase establishes the first-party SkillLayer brand foundation before broad UI rollout. It centralizes default product identity, asset paths, technical disclosure naming, enterprise override precedence, and reproducible logo derivative generation from the committed canonical SVG.

It is independently reviewable when brand helpers, metadata defaults, logo asset URLs, and asset drift checks can be verified without requiring the full app-shell theme replacement from Phase 09.
</domain>

<decisions>
## Implementation Decisions

### Brand identity defaults
- Default customer-visible product name is `SkillLayer`.
- Keep `skiLLLayer` only for repo/internal continuity where renaming would create unrelated churn.
- Technical disclosure name remains `Onyx` for preliminary allowlisted technical/admin/docs contexts that Phase 09/10 must verify.
- Primary demo chrome must have a clear path away from Onyx logo, Onyx favicon, and Onyx title defaults.

### Canonical logo and derivative assets
- `web/public/skilllayer/source/SkillLayer.svg` is the committed source of truth for first-pass default logo derivatives.
- `SKILLLAYER_SVG_PATH` is only an optional refresh input for copying an external design source into the committed source before generation.
- Do not recreate, redraw, or substitute an alternate mark unless the user explicitly reopens logo exploration.
- First-party default assets live under `web/public/skilllayer/`.
- Generated default assets must have stable public URLs and must not receive upload-logo cache-busters.
- Derived assets must be checked for legibility at 16px, 24px, and 32px.
- Missing committed source or invalid SVG is a blocker; generated asset drift means run `npm run brand:assets`.
- If separate dark/logotype masters are unavailable, deterministic fallback derivatives are acceptable only when the generator reports the limitation and the outputs are checked in.

### Enterprise override precedence
- Customer/admin uploaded enterprise application name and logo settings win over SkillLayer defaults.
- Only mutable uploaded enterprise logo URLs receive cache-busters.
- Static SkillLayer default assets keep stable URLs.

### Technical disclosure boundary
- `Powered by Onyx` and Onyx substrate copy are preliminarily allowed only in technical/admin/about/docs contexts that explain indexing, retrieval, diagnostics, or project history.
- `Powered by Onyx`, Onyx logo, Onyx favicon, and Onyx title defaults are not allowed as primary demo chrome.
- Phase 08 defines this boundary for later leakage checks; it does not claim broad UI cleanup is complete.

### the agent's Discretion
- The executor may choose exact helper names and file-local factoring, but the plan should prefer a small `web/src/lib/brand.ts` contract over spreading literals across metadata, logo, and asset-generation code.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before implementation.**

### Project and frontend rules
- `AGENTS.md` - project rules, planning shape, PR checklist, strict typing, and frontend/backend boundaries.
- `web/AGENTS.md` - frontend standards: Opal-first components, no raw controls, color-token usage, no broad `dark:` Tailwind modifiers, and absolute imports.

### Phase source material
- `.planning/imports/skilllayer-brand-foundation-prd.md` - locked PRD for this phase.
- `.planning/ROADMAP.md` - Phase 08 scope, non-goals, acceptance criteria, and dependencies.
- `.planning/STATE.md` - current project decisions and active trust-packet state.
- `.planning/phases/08-skilllayer-brand-foundation/08-RESEARCH.md` - repo-local research summary for brand defaults, assets, leakage, and verification.
- `.planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md` - verification plan for brand defaults, assets, leakage boundaries, and logo geometry.

### Existing implementation surfaces
- `web/src/providers/DynamicMetadata.tsx` - runtime title/favicon fallback currently defaults to `Onyx` and `/onyx.ico`.
- `web/src/app/layout.tsx` - server metadata currently defaults to `Onyx`.
- `web/src/refresh-components/Logo.tsx` - logo rendering, enterprise logo cache-busting, display styles, and current primary `Powered by Onyx` chrome.
- `web/src/interfaces/settings.ts` - enterprise settings contract for application name and logo settings.
- `web/package.json` - package scripts for future asset drift checks.

### Asset source
- `web/public/skilllayer/source/SkillLayer.svg` - committed canonical source logo SVG for first-pass default derivatives.
</canonical_refs>

<specifics>
## Specific Ideas

- Create `web/src/lib/brand.ts` with constants for `DEFAULT_PRODUCT_NAME`, `TECHNICAL_DISCLOSURE_PRODUCT_NAME`, SkillLayer favicon URL, SkillLayer mark/logotype URLs, and helper behavior for enterprise overrides.
- Keep helper behavior explicit: enterprise `application_name` overrides `SkillLayer`; enterprise `use_custom_logo` switches to `/api/enterprise-settings/logo?v=...`; static SkillLayer URLs do not get `?v=`.
- Add `web/scripts/generate-skilllayer-assets.mjs` with normal and `--check` modes. The check mode must fail when checked-in assets drift from the committed canonical SVG and tell the executor to run `npm run brand:assets`.
- Treat missing committed source or invalid SVG as blocker failures. Treat unavailable dark/logotype masters as deterministic documented fallbacks, not silent success.
- Generate or plan for `skilllayer-logo.svg`, `skilllayer-logo-dark.svg`, `skilllayer-logotype.svg`, `skilllayer-logotype-dark.svg`, `skilllayer-favicon.ico`, and PNG fallbacks under `web/public/skilllayer/`.
- Unit tests should prove the brand contract before Phase 09 consumes it broadly.
</specifics>

<deferred>
## Deferred Ideas

- Full app-shell theme and primary chrome replacement; planned in Phase 09.
- Playwright screenshot matrix, demo kit, and confused-user readiness gate; planned in Phase 10.
- Repo/package/backend rename from `skiLLLayer` or Onyx.
- External website, deck theme, marketing page, fake skill cards, fake catalog breadth, or runtime trust-packet behavior.
- Replacing every Opal logo/icon export.
</deferred>

---

*Phase: 08-skilllayer-brand-foundation*
*Context gathered: 2026-05-27 via PRD Express Path*
