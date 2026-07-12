# Phase 08: SkillLayer Brand Foundation - Research

**Researched:** 2026-05-27
**Domain:** SkillLayer brand contract, default metadata, logo assets, and enterprise override foundation
**Confidence:** HIGH

## Summary

Phase 08 should create a small first-party brand contract and reproducible asset pipeline without attempting the full visual rollout. The current code has three separate default identity seams: server metadata in `web/src/app/layout.tsx`, runtime metadata in `web/src/providers/DynamicMetadata.tsx`, and logo rendering in `web/src/refresh-components/Logo.tsx`. All three currently have Onyx defaults. The imported brand direction and engineering review notes require those defaults to share one SkillLayer contract while preserving enterprise white-label overrides.

The safest implementation plan is foundation-first:

1. Add `web/src/lib/brand.ts` with default product names, technical disclosure naming, stable static asset URLs, and enterprise override helpers.
2. Add generated first-party assets under `web/public/skilllayer/` from `web/public/skilllayer/source/SkillLayer.svg`.
3. Add an asset generator with `--check` drift mode.
4. Wire server/runtime metadata defaults to the brand contract and test override/cache-buster behavior.
5. Add minimal logo primitives or helper outputs with fixed geometry, but defer broad app-shell replacement to Phase 09.

This keeps Phase 08 independently reviewable: tests can prove defaults, override precedence, static URL stability, and asset drift without needing Playwright coverage or full theme rollout.

## Source Material Coverage

| Source | Relevant Findings | Phase 08 Planning Impact |
| --- | --- | --- |
| Imported brand direction summary | Public UI should use `SkillLayer`; committed source is `web/public/skilllayer/source/SkillLayer.svg`; default assets should live under `web/public/skilllayer/`; enterprise uploads win; no Onyx-first demo chrome. | Lock the brand contract and asset pipeline before broad UI changes. |
| Imported engineering review notes | Critical paths include brand helper defaults, metadata/logo unit coverage, asset generator normal/check mode, stable static URLs, and render verification at favicon/sidebar/app-icon sizes. | Include explicit tests and source gates for helpers, metadata, asset drift, and logo geometry. |
| Imported task mapping | T1 brand contract, T2 logo/assets, T5 unit tests, T7 asset drift checks are Phase 08-relevant. | Map plan tasks directly to these source tasks; leave T3/T4/T6/T8 for later phases. |
| `web/AGENTS.md` | Use Opal/refresh systems, absolute imports, custom color tokens, no new external icon library, and no broad `dark:` Tailwind classes. | Keep logo/asset work local and do not import new icon packages. |

## Existing Code Patterns

### Runtime Metadata

`web/src/providers/DynamicMetadata.tsx`:
- Reads `enterpriseSettings` from `useSettingsContext`.
- Sets `document.title` to `enterpriseSettings?.application_name || "Onyx"`.
- Uses `/api/enterprise-settings/logo?v=${cacheBuster}` when `use_custom_logo` is true.
- Falls back to `/onyx.ico`.

Planning implication: replace literals with brand helpers while preserving the custom-logo cache-buster only for the uploaded logo endpoint.

### Server Metadata

`web/src/app/layout.tsx`:
- Exports static `metadata` with title `Onyx`.
- Description is currently generic document-answering copy.

Planning implication: use the brand contract for default title and optionally description. The phase should not require a marketing copy expansion; keep the change narrow to default identity.

### Logo Rendering

`web/src/refresh-components/Logo.tsx`:
- Preserves enterprise custom logo rendering with `/api/enterprise-settings/logo?v=${logoBuster}`.
- Falls back to `SvgOnyxLogo` or `SvgOnyxLogoTyped`.
- Renders `Powered by Onyx` in the primary logo block unless a toggle disables it.

Planning implication: Phase 08 can introduce SkillLayer logo primitives and helper outputs, but Phase 09 should do the broad replacement of primary chrome and move technical disclosure out of `Logo`.

### Enterprise Settings

`web/src/interfaces/settings.ts` includes:
- `application_name: string | null`
- `use_custom_logo: boolean`
- `use_custom_logotype: boolean`
- `logo_display_style: "logo_and_name" | "logo_only" | "name_only" | null`

Planning implication: helper tests should use these existing fields; no new settings contract is needed for Phase 08.

## Recommended Task Boundaries

### Task 08-01: Brand Contract

Owns:
- `web/src/lib/brand.ts`
- `web/src/lib/brand.test.ts`
- default product name
- technical disclosure label
- stable asset URL constants
- enterprise override helper behavior

Avoid:
- Changing broad app shell chrome.
- Creating environment flags not requested by the PRD.

### Task 08-02: Asset Generation

Owns:
- `web/scripts/generate-skilllayer-assets.mjs`
- `web/public/skilllayer/*`
- `web/package.json` scripts for asset generation/checking

Key risks:
- The committed source SVG must be portable. The generator should read `web/public/skilllayer/source/SkillLayer.svg`; `SKILLLAYER_SVG_PATH` is only an optional refresh input for copying an external design source into that committed path before generation.
- Missing committed source or invalid SVG must fail as a blocker.
- The check mode must fail clearly when derivatives drift and tell the executor to run `npm run brand:assets`.
- If separate dark/logotype masters cannot be generated from the single source SVG, the generator should create deterministic fallback derivatives and report that limitation.

### Task 08-03: Metadata Defaults

Owns:
- `web/src/providers/DynamicMetadata.tsx`
- `web/src/app/layout.tsx`
- focused tests for default title/favicon and custom-logo cache-busting

Key risks:
- Applying cache-busters to static SkillLayer defaults would cause noisy URLs and test drift.
- Runtime `DynamicMetadata` should still honor enterprise settings when present.

### Task 08-04: Logo Foundation Tests

Owns:
- `web/src/refresh-components/Logo.tsx`
- `web/src/refresh-components/Logo.test.tsx`
- any small local SkillLayer mark/logotype component introduced for the default foundation

Key risks:
- Replacing all primary chrome in Phase 08 would blur scope with Phase 09.
- Logo components need explicit dimensions to avoid app-shell layout shift when Phase 09 applies them.

## Risks And Mitigations

| Risk | Mitigation |
| --- | --- |
| Phase 08 accidentally becomes full theme rollout | Keep Phase 08 to helpers, metadata defaults, default assets, and tests; defer broad auth/sidebar/error/admin replacements to Phase 09. |
| Static assets receive upload cache-busters | Add unit assertions that SkillLayer asset URLs are stable and only `/api/enterprise-settings/logo` gets `?v=`. |
| Enterprise white-label behavior regresses | Unit test custom application name and custom logo precedence. |
| Missing or invalid committed source SVG | Make the generator and check mode fail as blockers until `web/public/skilllayer/source/SkillLayer.svg` is restored or refreshed. |
| Canonical logo derivatives drift | Add normal and `--check` generator modes, include `npm run brand:assets:check` in verification, and make drift output point to `npm run brand:assets`. |
| Separate dark/logotype masters are unavailable | Use deterministic fallback derivatives derived from the committed source and report the limitation in generator output. |
| Onyx technical disclosure is erased everywhere or allowlisted too broadly | Keep `TECHNICAL_DISCLOSURE_PRODUCT_NAME` explicit and define preliminary allowlist categories for Phase 09/10: admin diagnostics, docs/about copy, and indexing/retrieval explanations only. |

## Verification Architecture

Phase 08 should pass with static and unit verification only:

- `cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx`
- `cd web && npm run brand:assets:check`
- `cd web && npm run types:check`
- `cd web && npm run lint`
- `rg -n "SkillLayer" web/src/lib/brand.ts web/src/providers/DynamicMetadata.tsx web/src/app/layout.tsx`
- `rg -n "/onyx.ico|Powered by Onyx|SvgOnyxLogoTyped" web/src/refresh-components/Logo.tsx web/src/providers/DynamicMetadata.tsx web/src/app/layout.tsx` with expected remaining hits documented as preliminary technical disclosure or deferred Phase 09 work only.

## Research Complete

Phase 08 is ready to plan. The independently reviewable unit is the brand contract plus asset foundation, not the full visible rebrand.
