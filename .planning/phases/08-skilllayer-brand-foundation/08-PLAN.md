---
phase: 8
plan: 08-skilllayer-brand-foundation
type: execute
wave: 1
depends_on: []
files_modified:
  - web/src/lib/brand.ts
  - web/src/lib/brand.test.ts
  - web/src/providers/DynamicMetadata.tsx
  - web/src/providers/DynamicMetadata.test.tsx
  - web/src/app/layout.tsx
  - web/src/refresh-components/Logo.tsx
  - web/src/refresh-components/Logo.test.tsx
  - web/scripts/generate-skilllayer-assets.mjs
  - web/public/skilllayer/
  - web/package.json
revision: 1
autonomous: true
requirements:
  - Phase 08 AC 1: default customer-visible product name is SkillLayer
  - Phase 08 AC 2: canonical logo path is named and is sole source for generated default assets
  - Phase 08 AC 3: first-pass default asset target is web/public/skilllayer/
  - Phase 08 AC 4: enterprise custom name/logo settings override SkillLayer defaults
  - Phase 08 AC 5: static SkillLayer asset URLs are stable and do not receive upload-logo cache-busters
  - Phase 08 AC 6: primary demo chrome has no dependency on Onyx logo, Onyx favicon, or Onyx title defaults once implementation is complete
  - Phase 08 AC 7: technical disclosure copy can still say Onyx powers indexing/retrieval in allowlisted technical contexts
source_tasks:
  - T1
  - T2
  - T5
  - T7
---

# Phase 08 Plan: SkillLayer Brand Foundation

<objective>
Create the SkillLayer brand foundation: one typed brand contract, generated default assets from the canonical logo source, stable asset URLs, metadata defaults, and focused tests proving enterprise overrides still win.
</objective>

<must_haves>
- Default customer-visible product name is `SkillLayer`.
- The committed source `web/public/skilllayer/source/SkillLayer.svg` is the source of truth for generated default logo derivatives.
- `SKILLLAYER_SVG_PATH` may be used only to refresh the committed source from an external design source before generation.
- Default assets live under `web/public/skilllayer/` and use stable public URLs.
- Enterprise `application_name` and custom logo settings override SkillLayer defaults.
- Static SkillLayer asset URLs do not receive upload-logo cache-busters.
- Server and runtime metadata have a path away from `Onyx` title and `/onyx.ico` defaults.
- Technical disclosure naming remains explicit so Phase 09/10 can allow Onyx substrate copy only in scoped technical contexts.
</must_haves>

<scope_fence>
## Non-Goals

- Do not rename the repository, package names, backend modules, or historical docs.
- Do not replace every Opal logo export.
- Do not implement the full app-shell theme or demo-visible leakage cleanup; Phase 09 owns that.
- Do not create fake skill cards, fake catalog breadth, a marketing landing page, or runtime trust-packet behavior.
- Do not add new user-facing theme enum values or broad visual redesign in this phase.
</scope_fence>

<source_material>
## Source Material

- Imported PRD: `.planning/imports/skilllayer-brand-foundation-prd.md`.
- Phase context: `.planning/phases/08-skilllayer-brand-foundation/08-CONTEXT.md`.
- Phase research: `.planning/phases/08-skilllayer-brand-foundation/08-RESEARCH.md`.

This plan covers T1, T2 foundation work, T5 unit coverage, and T7 asset drift check. T3 theme, T4 broad chrome leakage, T6 Playwright matrix, and T8 demo artifact are intentionally left to Phases 09 and 10.
</source_material>

<threat_model>
## Brand Foundation Threat Model

**Threat:** Enterprise white-label deployments regress because SkillLayer defaults override custom uploaded name/logo settings.
**Mitigation:** Brand helpers must take enterprise settings as input and tests must prove custom application name and custom logo endpoint win over defaults.

**Threat:** Static SkillLayer assets get upload-logo cache-busters, creating unstable URLs and noisy metadata.
**Mitigation:** Tests must assert static `/skilllayer/...` URLs are returned without `?v=` while `/api/enterprise-settings/logo` receives cache-busting only when `use_custom_logo` is true.

**Threat:** The committed canonical SVG is missing or invalid.
**Mitigation:** `web/scripts/generate-skilllayer-assets.mjs` and `--check` must fail as blockers until `web/public/skilllayer/source/SkillLayer.svg` is restored or refreshed via `SKILLLAYER_SVG_PATH`.

**Threat:** Generated assets drift from the committed canonical SVG.
**Mitigation:** Add `web/scripts/generate-skilllayer-assets.mjs --check` and package script `brand:assets:check`; verification fails on drift and tells the executor to run `npm run brand:assets`.

**Threat:** Separate dark/logotype masters cannot be generated from the single source SVG.
**Mitigation:** Use a deterministic documented fallback derived from the committed source. The fallback is acceptable only when generated, checked in, and reported by the generator; it must not be a silent pass.

**Threat:** The phase erases honest Onyx technical disclosure everywhere.
**Mitigation:** Keep a technical disclosure product name in the brand contract and define only preliminary allowlist categories for Phase 09/10 leakage checks. Phase 08 does not claim broad cleanup is complete.
</threat_model>

<tasks>
<task id="08-01" type="execute">
<title>Add the typed SkillLayer brand contract</title>
<files>
- web/src/lib/brand.ts
- web/src/lib/brand.test.ts
- web/src/interfaces/settings.ts
</files>
<read_first>
- web/src/interfaces/settings.ts
- web/src/providers/DynamicMetadata.tsx
- web/src/refresh-components/Logo.tsx
- web/src/app/layout.tsx
- .planning/imports/skilllayer-brand-foundation-prd.md
- .planning/phases/08-skilllayer-brand-foundation/08-CONTEXT.md
</read_first>
<action>
Create `web/src/lib/brand.ts` as the single first-pass brand contract. Include concrete exported values for default customer-visible product name `SkillLayer`, technical disclosure product name `Onyx`, default favicon path under `/skilllayer/`, default mark/logotype asset paths under `/skilllayer/`, and helper functions that resolve display product name, favicon URL, logo URL, and whether an enterprise custom logo is active from the existing enterprise settings shape. The helper behavior must make `enterpriseSettings.application_name` override `SkillLayer`, make `enterpriseSettings.use_custom_logo` choose `/api/enterprise-settings/logo`, and keep static SkillLayer URLs stable without cache-buster query strings.
</action>
<acceptance_criteria>
- `web/src/lib/brand.ts` exists and exports a default product name equal to `SkillLayer`.
- `web/src/lib/brand.ts` exports a technical disclosure name equal to `Onyx`.
- `web/src/lib/brand.ts` contains stable `/skilllayer/` default favicon and logo asset paths.
- `web/src/lib/brand.test.ts` proves enterprise application name overrides `SkillLayer`.
- `web/src/lib/brand.test.ts` proves static SkillLayer asset URLs do not include `?v=`.
- `web/src/lib/brand.test.ts` proves custom uploaded logo selection uses `/api/enterprise-settings/logo`.
- No new enterprise settings fields are added for this phase.
</acceptance_criteria>
<done>
- The brand contract is the single source for default product name, technical disclosure name, and SkillLayer static asset URLs.
- Focused helper tests pass for default values, enterprise overrides, custom-logo detection, and stable static URLs.
- Downstream Phase 09 code can import brand helpers without duplicating literal `SkillLayer` or `/skilllayer/` defaults.
</done>
<verify>
cd web && npm test -- --runTestsByPath src/lib/brand.test.ts && npm run types:check
</verify>
</task>

<task id="08-02" type="execute">
<title>Add canonical SkillLayer assets and drift check</title>
<files>
- web/scripts/generate-skilllayer-assets.mjs
- web/public/skilllayer/skilllayer-logo.svg
- web/public/skilllayer/skilllayer-logo-dark.svg
- web/public/skilllayer/skilllayer-logotype.svg
- web/public/skilllayer/skilllayer-logotype-dark.svg
- web/public/skilllayer/skilllayer-favicon.ico
- web/public/skilllayer/
- web/package.json
</files>
<read_first>
- web/public/skilllayer/source/SkillLayer.svg
- web/package.json
- web/public/logo.svg
- web/public/logo.png
- web/public/logotype.png
- .planning/imports/skilllayer-brand-foundation-prd.md
</read_first>
<action>
Add `web/scripts/generate-skilllayer-assets.mjs` that derives the first-pass SkillLayer web assets from `web/public/skilllayer/source/SkillLayer.svg`. The script must support normal generation and `--check` drift mode. `SKILLLAYER_SVG_PATH` is optional and may only be used to refresh the committed source from an external design source before deriving outputs. Add package scripts `brand:assets` and `brand:assets:check`. Generate checked-in default assets under `web/public/skilllayer/` with stable filenames for logo, dark logo, logotype, dark logotype, favicon, and PNG demo fallbacks. Missing committed source or invalid SVG is a blocker. Drift check failure means the generated outputs are stale and the executor should run `npm run brand:assets`. If separate dark/logotype masters cannot be generated automatically from the source SVG without extra design input, write the smallest deterministic fallback derivative and make the generator report that limitation instead of silently passing.
</action>
<acceptance_criteria>
- `web/scripts/generate-skilllayer-assets.mjs` exists and reads `web/public/skilllayer/source/SkillLayer.svg`.
- The script supports optional `SKILLLAYER_SVG_PATH` refresh input without making external paths part of the committed contract.
- The script exits nonzero when the committed source is missing or invalid.
- The script supports a `--check` mode that exits nonzero when generated outputs drift and explains to run `npm run brand:assets`.
- Deterministic fallbacks for unavailable dark/logotype masters are documented by the generator output.
- `web/package.json` has `brand:assets` and `brand:assets:check` scripts.
- `web/public/skilllayer/` contains stable checked-in default asset files.
- Generated asset paths match the constants exported by `web/src/lib/brand.ts`.
- Running `npm run brand:assets:check` exits 0 after generation.
</acceptance_criteria>
<done>
- Canonical default assets are present under `web/public/skilllayer/`.
- The generator can refresh assets from the committed source, optionally updated from an external design source via `SKILLLAYER_SVG_PATH`.
- `brand:assets:check` proves checked-in assets match the canonical source-derived outputs.
</done>
<verify>
cd web && npm run brand:assets:check && npm run types:check
</verify>
</task>

<task id="08-03" type="execute">
<title>Wire metadata defaults to the brand contract</title>
<files>
- web/src/providers/DynamicMetadata.tsx
- web/src/providers/DynamicMetadata.test.tsx
- web/src/app/layout.tsx
- web/src/lib/brand.ts
</files>
<read_first>
- web/src/providers/DynamicMetadata.tsx
- web/src/app/layout.tsx
- web/src/lib/brand.ts
- web/src/interfaces/settings.ts
- web/jest.config.js
</read_first>
<action>
Update runtime metadata in `DynamicMetadata` and server metadata in `web/src/app/layout.tsx` to consume the SkillLayer brand contract instead of hardcoded `Onyx` and `/onyx.ico` defaults. Preserve the existing enterprise custom name behavior and the custom uploaded logo favicon cache-buster. The default runtime favicon must come from the stable SkillLayer favicon path under `/skilllayer/`, while the custom uploaded favicon must remain `/api/enterprise-settings/logo?v=${cacheBuster}`.
</action>
<acceptance_criteria>
- `web/src/app/layout.tsx` default metadata title is resolved from the SkillLayer brand contract.
- `DynamicMetadata` default document title is `SkillLayer` when enterprise settings are absent.
- `DynamicMetadata` default favicon href points under `/skilllayer/` when enterprise settings are absent.
- `DynamicMetadata` still uses enterprise `application_name` when provided.
- `DynamicMetadata` still cache-busts only the custom uploaded logo endpoint.
- `web/src/providers/DynamicMetadata.test.tsx` covers default title, default favicon, custom title override, and custom-logo favicon cache-busting.
</acceptance_criteria>
<done>
- Server metadata and runtime metadata default to SkillLayer identity through the brand contract.
- Enterprise application name and uploaded-logo favicon overrides still work.
- Metadata tests prove static SkillLayer favicon URLs are stable and uploaded-logo favicon URLs are cache-busted.
</done>
<verify>
cd web && npm test -- --runTestsByPath src/providers/DynamicMetadata.test.tsx && npm run types:check
</verify>
</task>

<task id="08-04" type="execute">
<title>Add SkillLayer logo foundation with fixed geometry</title>
<files>
- web/src/refresh-components/Logo.tsx
- web/src/refresh-components/Logo.test.tsx
- web/src/lib/brand.ts
- web/public/skilllayer/
</files>
<read_first>
- web/src/refresh-components/Logo.tsx
- web/src/lib/brand.ts
- web/src/interfaces/settings.ts
- web/AGENTS.md
- .planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md
</read_first>
<action>
Introduce the smallest logo foundation needed for SkillLayer defaults: default folded mark and full logotype rendering should use the stable SkillLayer asset paths from `web/src/lib/brand.ts` with explicit dimensions based on `DEFAULT_LOGO_SIZE_PX`. Preserve enterprise `logo_display_style`, `application_name`, and `use_custom_logo` behavior. Do not perform the full primary chrome cleanup here; if `Powered by Onyx` still exists after this task, document it as a Phase 09 leakage target unless it has already moved to a preliminary technical disclosure location such as admin diagnostics, about/docs copy, or indexing/retrieval explanation text.
</action>
<acceptance_criteria>
- Default folded logo path uses a SkillLayer mark asset under `/skilllayer/`.
- Default full logo/logotype path uses a SkillLayer logotype or mark-plus-name asset under `/skilllayer/`.
- Custom uploaded logo behavior remains available and still uses `/api/enterprise-settings/logo?v=`.
- Logo image/mark rendering has explicit height/width or equivalent fixed geometry so app-shell layout does not shift while loading.
- `web/src/refresh-components/Logo.test.tsx` covers folded default, full default, custom logo, name-only, logo-only, and fixed-geometry behavior.
- Any remaining `Powered by Onyx` primary-logo rendering is recorded as a Phase 09 target, not treated as Phase 08 complete leakage cleanup or broadly allowlisted.
</acceptance_criteria>
<done>
- Default logo rendering has a SkillLayer folded mark and full default identity path backed by stable brand assets.
- Existing enterprise custom-logo and display-style behavior remains covered.
- Remaining primary-chrome disclosure cleanup, if any, is explicitly handed to Phase 09 rather than hidden as complete.
</done>
<verify>
cd web && npm test -- --runTestsByPath src/refresh-components/Logo.test.tsx && npm run types:check && npm run lint
</verify>
</task>
</tasks>

<verification>
## Phase Verification

Run after all tasks:

```bash
cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx
cd web && npm run brand:assets:check
cd web && npm run types:check
cd web && npm run lint
rg -n "DEFAULT_PRODUCT_NAME|TECHNICAL_DISCLOSURE" web/src/lib/brand.ts
rg -n "/skilllayer/" web/src/lib/brand.ts web/src/providers/DynamicMetadata.tsx web/src/app/layout.tsx web/src/refresh-components/Logo.tsx
```

Manual verification:

- Confirm `web/public/skilllayer/source/SkillLayer.svg` exists and is valid before asset generation.
- When refreshing from an external design source, set `SKILLLAYER_SVG_PATH` only for that run and commit the updated source plus generated derivatives.
- Render generated logo/favicon derivatives at 16px, 24px, and 32px and confirm the mark remains legible.
</verification>

<success_criteria>
- Brand defaults are centralized and strictly typed.
- Canonical SkillLayer assets are generated and drift-checkable.
- Metadata defaults no longer hardcode Onyx title or `/onyx.ico`.
- Enterprise white-label overrides continue to win over SkillLayer defaults.
- Phase 09 can consume brand helpers/assets without inventing another brand path.
</success_criteria>
