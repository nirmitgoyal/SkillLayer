# Phase 10: SkillLayer Demo QA And Readiness - Research

**Researched:** 2026-05-27
**Domain:** Brand rollout QA evidence, screenshot matrix, leakage checks, demo kit, and confused-user readiness gate
**Confidence:** HIGH

## Summary

Phase 10 should not broaden implementation scope. Its job is to prove that Phases 08 and 09 solved the actual user-signal problem: the product no longer feels like Onyx with SkillLayer layered on top during the first few seconds of a demo.

The right plan is evidence-driven:

1. Confirm preconditions: Phase 08/09 artifacts exist and the local web stack serves the intended checkout.
2. Run static and unit checks: asset drift, leakage, focused Jest, TypeScript.
3. Run browser brand smoke and screenshot/visual matrix.
4. Save an indexed demo kit with required screenshots, logo/favicon previews, before/after comparison, demo opener, and technical disclosure line.
5. Run the confused-user gate and record the answer. Yes, unclear, or unavailable blocks readiness.

## GStack Task Mapping

| GStack Task | Phase 10 Use |
| --- | --- |
| T6 Browser tests | Run/complete Playwright brand smoke and visual QA matrix with screenshot evidence. |
| T7 Static checks | Run/record asset drift and path-scoped leakage checks with allowlist evidence. |
| T8 Demo artifact | Create before/after demo artifact and run the confused-user check. |

T1 through T5 are dependencies from Phases 08 and 09; Phase 10 should verify them rather than reimplement them.

## QA Preconditions

- Phase 08 brand foundation has produced brand helpers, generated assets, and asset drift script.
- Phase 09 theme/chrome has produced SkillLayer theme, leakage scanner, and brand smoke spec.
- Local web server at `localhost:3000` must be serving the intended checkout. Memory and AGENTS guidance warn that Docker/nginx output can be stale; do not treat a stale browser screenshot or `curl -I` response as current source proof.
- The QA report must include source-backed proof: current branch/commit, dirty-state summary, server URL, process/container provenance, current-checkout launch or rebuild evidence, and browser-observed SkillLayer title/favicon/theme evidence from that target.
- Use the seeded admin account `admin_user@example.com` / `TestPassword123!` if login is needed.
- Generated-skill detail evidence should use current real reviewer state when available; fixtures are acceptable for automated visual tests, but the demo kit must label fixture-backed evidence if used.

## Required Evidence Matrix

| Evidence | Route/Surface | Required Proof |
| --- | --- | --- |
| Browser identity | `/auth/login` and `/app` | Title is `SkillLayer`; favicon points under `/skilllayer/`. |
| Login/auth | `/auth/login` | SkillLayer mark/name visible; no primary Onyx/Danswer chrome. |
| App shell expanded | `/app` | Expanded sidebar/header identity is SkillLayer. |
| App shell collapsed | `/app` | Collapsed mark is SkillLayer and geometry is stable. |
| Skills index | `/app/skills` | Real or fixture-backed generated-skill state, status hierarchy readable. |
| Skill detail ready | `/app/skills/{slug}` | Ready state, source/test/PR status readable and no primary Onyx chrome. |
| Skill detail blocked/stale | `/app/skills/{slug}` or fixture state | Blocked/stale state remains readable and semantically distinct. |
| Admin theme preview | `/admin/theme` | Default preview is SkillLayer; enterprise override remains understandable. |
| Admin add connector | `/admin/add-connector` | Demo-visible chrome is SkillLayer; technical connector docs may mention Onyx only if allowlisted. |
| Empty/error state | selected route/state | Primary fallback identity is SkillLayer, not Onyx. |

## Demo Kit Contents

- Logo sheet.
- Favicon preview.
- Light app-shell screenshot.
- Dark app-shell screenshot.
- Trust-packet detail screenshot.
- Before/after identity leakage comparison.
- Two-line demo opener: `SkillLayer turns approved company knowledge into source-backed skills your engineers can review and merge. Each generated Skill Folder carries source evidence, tests, runtime notes, and a GitHub PR review path.`
- Technical disclosure line: `Onyx powers indexing and retrieval for this deployment; SkillLayer is the product layer for source-backed skill compilation and review.`
- Confused-user answer and readiness decision.
- Source-backed browser proof and screenshot index, with repo-relative links under `.planning/qa/skilllayer-brand/`.

## Risks And Mitigations

| Risk | Mitigation |
| --- | --- |
| Screenshots are captured against a stale server | Record server URL, current branch/commit, dirty state, process/container provenance, and current-checkout launch or rebuild evidence; if stale or unproven, block browser readiness. |
| Fixture-backed screenshots are mistaken for live generated-skill state | Label fixture-backed automated screenshots clearly and prefer live `refund_eligibility` state for the demo kit when available. |
| Leakage scanner allowlist hides real first-impression leakage | Include manual review of allowlist and browser screenshots in the demo report. |
| The confused-user gate is skipped or ambiguous | Make it an explicit task with accepted values `yes`, `no`, `unclear`, and `unavailable`; only `no` can pass when automated/source-backed evidence is green. |
| Phase 10 starts implementing broad theme fixes | Route new identity defects back to Phase 09 or a follow-up, except for test/report artifact changes needed to record evidence. |

## Verification Architecture

Automated commands:

- `cd web && npm run brand:assets:check`
- `cd web && npm run brand:leakage:check`
- `cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts`
- `cd web && npm run types:check`
- `cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin`
- `cd web && VISUAL_REGRESSION=true npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin`

Manual gates:

- Confirm local server serves intended checkout.
- Review screenshot matrix.
- Ask the stakeholder who raised the original concern, or a non-implementing product/design reviewer if unavailable, and record the exact confused-user question with reviewer/evidence context.

## Research Complete

Phase 10 is ready to plan as a QA/readiness evidence phase with explicit blockers when evidence or user perception fails.
