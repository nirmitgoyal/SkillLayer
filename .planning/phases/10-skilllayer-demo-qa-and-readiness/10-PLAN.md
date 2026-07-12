---
phase: 10
plan: 10-skilllayer-demo-qa-and-readiness
type: execute
wave: 1
depends_on:
  - 08-skilllayer-brand-foundation
  - 09-skilllayer-theme-and-primary-chrome
files_modified:
  - web/tests/e2e/skilllayer-brand.spec.ts
  - web/tests/e2e/skilllayer-brand-visual.spec.ts
  - web/tests/e2e/utils/visualRegression.ts
  - .planning/qa/skilllayer-brand/
revision: 1
autonomous: false
requirements:
  - Phase 10 AC 1: first five seconds show SkillLayer identity in browser title, favicon, login/auth, sidebar/header, and visible app shell
  - Phase 10 AC 2: demo path does not show Onyx logo, Onyx favicon, Onyx title, Danswer copy, default Onyx logo assets, or Powered by Onyx primary chrome
  - Phase 10 AC 3: app skills and skill detail screenshots use real generated-skill state and preserve hierarchy
  - Phase 10 AC 4: light and dark screenshots pass visual QA for required matrix
  - Phase 10 AC 5: asset drift and leakage checks are executable and pass with explicit allowlist
  - Phase 10 AC 6: demo kit includes before/after artifact and technical disclosure line
  - Phase 10 AC 7: confused-user check is recorded and yes/unclear/unavailable block readiness
source_tasks:
  - T6
  - T7
  - T8
---

# Phase 10 Plan: SkillLayer Demo QA And Readiness

<objective>
Prove the SkillLayer brand rollout is demo-ready by running asset/leakage/unit/browser/visual checks, saving screenshot evidence and a compact demo kit, and recording the confused-user gate answer.
</objective>

<must_haves>
- Evidence is captured against the intended checkout and a healthy, source-backed local web stack.
- Browser title, favicon, login/auth, sidebar/header, and visible app shell show SkillLayer identity in the first five seconds.
- Demo path has no primary Onyx/Danswer chrome outside allowlisted technical disclosure.
- `/app/skills` and skill detail screenshots use real generated-skill state where available and preserve reviewer hierarchy.
- Light and dark screenshot QA covers login/auth, app shell, skills index, skill detail, admin theme preview, admin add-connector, and one empty/error state.
- Asset drift and leakage checks pass with explicit allowlist.
- Demo kit includes logo sheet, favicon preview, app shell screenshots, trust-packet detail screenshot, two-line opener, technical disclosure line, and before/after comparison.
- The confused-user question is asked exactly; yes, unclear, or unavailable answers block readiness.
</must_haves>

<scope_fence>
## Non-Goals

- Do not ship fake generated skills only to make screenshots look full.
- Do not add website, deck, or marketing-page scope.
- Do not treat screenshot success as proof of trust-packet runtime readiness.
- Do not remove allowed technical Onyx disclosures from admin/docs/deployment contexts.
- Do not change trust-packet generation, GitHub PR review, import, activation, sandbox push, or runtime behavior.
</scope_fence>

<source_material>
## Committed Source Material

- `.planning/imports/skilllayer-demo-qa-prd.md` captures the approved brand direction, engineering review notes, and demo-readiness task mapping.
- `.planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md` defines asset and brand-foundation checks.
- `.planning/phases/09-skilllayer-theme-and-primary-chrome/09-VALIDATION.md` defines leakage, status, and browser-smoke checks.
- `.planning/ROADMAP.md` records the Phase 10 scope, dependencies, and acceptance criteria.

This plan covers T6, T7, and T8. It verifies T1 through T5 outputs from Phases 08 and 09 but does not reimplement them.
</source_material>

<threat_model>
## Demo Readiness Threat Model

**Threat:** QA screenshots come from a stale Docker/nginx `localhost:3000` rather than the intended checkout.
**Mitigation:** Record branch, commit, server URL, process/container provenance, and source-backed browser proof before accepting browser evidence.

**Threat:** Automated checks pass while the original user perception problem remains.
**Mitigation:** The confused-user gate is mandatory, manual, and blocks readiness on yes, unclear, or unavailable.

**Threat:** Fake fixture data makes the demo look more complete than the product.
**Mitigation:** Prefer live generated-skill reviewer state; label fixture-backed screenshots when used; never add fake skill breadth for screenshots.

**Threat:** Allowed technical Onyx disclosure is removed or forbidden leakage is allowlisted accidentally.
**Mitigation:** Save leakage allowlist review notes and include a technical disclosure line in the demo kit.
</threat_model>

<tasks>
<task id="10-01" type="execute" autonomous="false">
<title>Confirm QA preconditions and capture before-state evidence</title>
<files>
- .planning/qa/skilllayer-brand/
</files>
<read_first>
- AGENTS.md
- .planning/imports/skilllayer-demo-qa-prd.md
- .planning/phases/08-skilllayer-brand-foundation/08-PLAN.md
- .planning/phases/09-skilllayer-theme-and-primary-chrome/09-PLAN.md
- .planning/phases/10-skilllayer-demo-qa-and-readiness/10-VALIDATION.md
</read_first>
<action>
Create the Phase 10 QA report under `.planning/qa/skilllayer-brand/` using repo-relative links for screenshots and command logs. Record current branch, short commit, dirty-state summary, server URL, date, process/container provenance, and whether the browser target is serving the checked-out source for that exact commit. `curl -I` alone is not source-backed proof. The report must include either a current-checkout dev-server launch log or a rebuild/container log tied to the recorded commit, plus browser-observed SkillLayer title/favicon/theme evidence from that target. If an accepted before-state artifact already exists, reference it; otherwise capture the current pre-change or pre-readiness Onyx leakage evidence for browser tab, favicon, sidebar/header, and login/auth. If the local server is stale, static-only, unproven, or unhealthy, record the exact blocker and do not mark browser evidence green.
</action>
<acceptance_criteria>
- A Phase 10 QA/readiness report file exists.
- The report records branch, short commit, dirty-state summary, server URL, process/container provenance, and date.
- The report proves the browser target is source-backed for the current checked-out commit, or marks browser evidence blocked.
- Stale Docker/nginx/static output without current-commit launch or rebuild evidence is marked blocking.
- The report links to an accepted before artifact or newly captured before-state screenshots.
- Stale or unhealthy local stack state is marked blocking for browser evidence.
- No product code is changed by this task.
</acceptance_criteria>
<done>
- QA evidence has a durable index location.
- Browser screenshots are tied to the intended checkout or blocked explicitly.
- The before/after comparison has a valid before side.
</done>
<verify>
git rev-parse --short HEAD && curl -I http://localhost:3000 && rg -n "Server URL|source-backed|stale|static|unhealthy|blocker|Branch|Commit|provenance|dirty" .planning/qa/skilllayer-brand 2>/dev/null
</verify>
</task>

<task id="10-02" type="execute">
<title>Run and record static, unit, asset, and leakage checks</title>
<files>
- .planning/qa/skilllayer-brand/
</files>
<read_first>
- web/package.json
- .planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md
- .planning/phases/09-skilllayer-theme-and-primary-chrome/09-VALIDATION.md
- .planning/imports/skilllayer-demo-qa-prd.md
</read_first>
<action>
Run the Phase 08 and Phase 09 static/unit verification commands and record concise outputs in the QA report: `brand:assets:check`, `brand:leakage:check`, focused Jest suites for brand helpers, metadata, logo, and trust-packet status separation, and `npm run types:check`. The leakage section must link scanner output and the allowlist review notes. If a command is missing because an earlier phase did not create it, mark readiness blocked with the missing command name rather than substituting a weaker check.
</action>
<acceptance_criteria>
- QA report records the result of `npm run brand:assets:check`.
- QA report records the result of `npm run brand:leakage:check`.
- QA report records the focused Jest command covering brand, metadata, logo, and status tests.
- QA report records `npm run types:check`.
- Missing commands or failing checks are marked as blockers with exact command names.
- Leakage allowlist notes are included or linked.
</acceptance_criteria>
<done>
- Static and unit readiness evidence is recorded.
- Asset drift and leakage checks are not hand-waved.
- Any missing prerequisite from Phase 08/09 is visible as a readiness blocker.
</done>
<verify>
cd web && npm run brand:assets:check && npm run brand:leakage:check && npm run types:check && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts
</verify>
</task>

<task id="10-03" type="execute">
<title>Run Playwright brand smoke and visual screenshot matrix</title>
<files>
- web/tests/e2e/skilllayer-brand.spec.ts
- web/tests/e2e/skilllayer-brand-visual.spec.ts
- web/tests/e2e/utils/visualRegression.ts
- .planning/qa/skilllayer-brand/
</files>
<read_first>
- web/playwright.config.ts
- web/tests/e2e/skilllayer-brand.spec.ts
- web/tests/e2e/skilllayer-trust-packet.spec.ts
- web/tests/e2e/fixtures/trustPacket.ts
- web/tests/e2e/global-setup.ts
- .planning/imports/skilllayer-demo-qa-prd.md
</read_first>
<action>
Run or complete Playwright brand smoke and visual screenshot matrix coverage only after task 10-01 has source-backed browser proof. The smoke must cover browser title/favicon, login identity, expanded app shell, collapsed app shell, `/app/skills`, one skill detail, and no forbidden primary Onyx chrome. The visual matrix must run with `VISUAL_REGRESSION=true` and capture login/auth, app shell expanded, app shell collapsed, skills index, skill detail ready state, blocked or stale skill detail state, admin theme preview, admin add-connector, and one empty/error state in required light/dark coverage. Save repo-relative screenshot paths and command results in the QA report.
</action>
<acceptance_criteria>
- `web/tests/e2e/skilllayer-brand.spec.ts` passes or its failure is recorded as a blocker.
- `web/tests/e2e/skilllayer-brand-visual.spec.ts` exists or missing visual coverage is recorded as a blocker.
- Visual run uses `VISUAL_REGRESSION=true`.
- Screenshot evidence exists for login/auth, expanded app shell, collapsed app shell, `/app/skills`, skill detail ready state, blocked/stale state, admin theme preview, admin add-connector, and one empty/error state.
- Screenshots use real generated-skill state where available; fixture-backed evidence is labeled.
- Browser evidence is not accepted if local stack is stale, static-only, unproven, or unhealthy.
</acceptance_criteria>
<done>
- Browser and visual evidence prove the canonical demo path.
- Required screenshot paths are indexed.
- Any missing visual/test prerequisite blocks readiness explicitly.
</done>
<verify>
cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin && VISUAL_REGRESSION=true npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin
</verify>
</task>

<task id="10-04" type="execute" autonomous="false">
<title>Assemble demo kit and run confused-user gate</title>
<files>
- .planning/qa/skilllayer-brand/
</files>
<read_first>
- .planning/imports/skilllayer-demo-qa-prd.md
- .planning/phases/10-skilllayer-demo-qa-and-readiness/10-VALIDATION.md
- .planning/qa/skilllayer-brand/
</read_first>
<action>
Assemble the demo kit under `.planning/qa/skilllayer-brand/`. Include a logo sheet, favicon preview, light/dark app shell screenshots, trust-packet detail screenshot, before/after comparison, two-line demo opener, technical Onyx disclosure line, command summary, leakage allowlist note, source-backed browser proof, and screenshot index. The answer must come from the stakeholder who raised the original "Onyx with SkillLayer on top" concern; if that person is unavailable, use a product/design reviewer who did not implement the phase and record the substitution. Show that reviewer the linked demo kit or screenshot index for the recorded commit and ask exactly: `Does this still feel like Onyx with SkillLayer on top?` Accepted values are `yes`, `no`, `unclear`, and `unavailable`. Record reviewer name/role, date, evidence link, screenshot context, answer, and notes. Mark readiness blocked for `yes`, `unclear`, `unavailable`, missing reviewer, or missing evidence link. Mark readiness passed only when the answer is `no` and all static/unit/browser/visual/source-backed evidence is green.
</action>
<acceptance_criteria>
- Demo kit artifact exists and links all required screenshots.
- Demo kit includes logo sheet and favicon preview.
- Demo kit includes a before/after identity leakage comparison.
- Demo kit includes the two-line demo opener.
- Demo kit includes the technical disclosure line: `Onyx powers indexing and retrieval for this deployment; SkillLayer is the product layer for source-backed skill compilation and review.`
- QA report contains the exact confused-user question, reviewer name/role, date, evidence link, screenshot context, accepted answer value, and notes.
- Yes, unclear, unavailable, missing reviewer, or missing evidence link marks readiness blocked.
- A no answer can mark readiness passed only if static/unit/browser/visual/source-backed evidence is green.
</acceptance_criteria>
<done>
- The brand rollout has a complete evidence package.
- Readiness state reflects both automated checks and the original perception gate.
- Follow-up routing is explicit when readiness is blocked.
</done>
<verify>
rg -n "Does this still feel like Onyx with SkillLayer on top\\?|Readiness:|before/after|technical disclosure|Reviewer:|Evidence link:|Answer: (yes|no|unclear|unavailable)" .planning/qa/skilllayer-brand 2>/dev/null
</verify>
</task>
</tasks>

<verification>
## Phase Verification

Run after all tasks:

```bash
cd web && npm run brand:assets:check
cd web && npm run brand:leakage:check
cd web && npm test -- --runTestsByPath src/lib/brand.test.ts src/providers/DynamicMetadata.test.tsx src/refresh-components/Logo.test.tsx src/lib/trustPacket/status.test.ts
cd web && npm run types:check
cd web && npx playwright test tests/e2e/skilllayer-brand.spec.ts --project=admin
cd web && VISUAL_REGRESSION=true npx playwright test tests/e2e/skilllayer-brand-visual.spec.ts --project=admin
rg -n "Does this still feel like Onyx with SkillLayer on top\\?|Readiness:|source-backed|Answer: (yes|no|unclear|unavailable)" .planning/qa/skilllayer-brand 2>/dev/null
```

Manual verification:

- Review screenshots for first-five-seconds SkillLayer identity.
- Confirm remaining Onyx mentions are technical disclosures only.
- Ask and record the confused-user gate with reviewer/evidence context.
</verification>

<success_criteria>
- Asset, leakage, unit, type, browser smoke, and visual matrix evidence is recorded.
- The required demo screenshot matrix exists and is indexed.
- Demo kit artifacts are saved in planning/QA locations.
- The confused-user answer is recorded with reviewer and evidence context.
- Readiness passes only if automated/source-backed evidence is green and the confused-user answer is no.
</success_criteria>
