---
phase: 8
slug: skilllayer-brand-foundation
status: ready
nyquist_compliant: true
wave_0_complete: true
created: 2026-05-27
---

# Phase 08 - Validation Strategy

> Per-phase validation contract for SkillLayer brand foundation execution.

## Test Infrastructure

| Property | Value |
| --- | --- |
| **Framework** | Jest for brand helper, metadata, and logo unit coverage; Node script for asset drift; TypeScript and oxlint for static checks |
| **Config files** | `web/jest.config.js`, `web/tsconfig.types.json`, `web/package.json` |
| **Quick run command** | `cd web && npm run types:check && npm run lint` |
| **Focused unit command** | `cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx` |
| **Asset drift command** | `cd web && npm run brand:assets:check` |
| **Source gate command** | `rg -n "DEFAULT_PRODUCT_NAME|TECHNICAL_DISCLOSURE" web/src/lib/brand.ts && rg -n "/skilllayer/" web/src/lib/brand.ts web/src/providers/DynamicMetadata.tsx web/src/app/layout.tsx` |

## Sampling Rate

- After task 08-01: run focused brand helper tests and TypeScript.
- After task 08-02: run asset drift check and TypeScript.
- After task 08-03: run metadata tests and source gates.
- After task 08-04: run logo tests, TypeScript, lint, and asset drift check.
- Before phase verification: run the complete focused unit command plus `npm run brand:assets:check`, `npm run types:check`, and `npm run lint`.

## Per-Task Verification Map

| Task ID | Requirement | Secure/Correct Behavior | Test Type | Automated Command |
| --- | --- | --- | --- | --- |
| 08-01 | Brand defaults and enterprise precedence | Default product is `SkillLayer`; technical disclosure label is explicit; enterprise name/logo overrides win | unit + source gate | `cd web && npm test -- --runTestsByPath src/lib/brand.test.ts && npm run types:check` |
| 08-02 | Canonical assets and drift detection | Assets are generated under `web/public/skilllayer/` from `web/public/skilllayer/source/SkillLayer.svg`; missing or invalid source blocks; `--check` drift tells the executor to run `npm run brand:assets` | script + source gate | `cd web && npm run brand:assets:check` |
| 08-03 | Metadata defaults | Runtime and server metadata default to SkillLayer title/favicon while custom upload favicon keeps cache-busting | unit + source gate | `cd web && npm test -- --runTestsByPath src/providers/DynamicMetadata.test.tsx && npm run types:check` |
| 08-04 | Logo foundation | Default logo helpers/components use SkillLayer asset URLs with fixed geometry; custom logo path remains supported | unit + static | `cd web && npm test -- --runTestsByPath src/refresh-components/Logo.test.tsx && npm run lint` |

## Manual-Only Verifications

| Behavior | Why Manual | Test Instructions |
| --- | --- | --- |
| 16px, 24px, and 32px derivative legibility | Favicon/sidebar mark legibility is visual and easy to miss in unit tests | Render generated assets at 16px, 24px, and 32px and confirm the mark is recognizable without a wordmark |
| Canonical logo source availability | Missing or invalid committed source SVG blocks generation | Confirm `web/public/skilllayer/source/SkillLayer.svg` exists and validates before running generation; use `SKILLLAYER_SVG_PATH` only to refresh that committed source from an external design source |
| Deterministic derivative fallback | Separate dark/logotype masters may not exist in the source SVG | Confirm the generator reports any deterministic fallback for dark/logotype outputs instead of silently treating it as a full source-derived master |

## Validation Sign-Off

- [x] All tasks have automated verify commands.
- [x] No code implementation is part of planning.
- [x] Phase 08 can be verified without Phase 09 or Phase 10.
- [x] Asset drift and enterprise override risks have explicit gates.
