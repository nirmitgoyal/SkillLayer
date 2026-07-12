# Phase 10: SkillLayer Demo QA And Readiness - Context

**Gathered:** 2026-05-27
**Status:** Ready for planning
**Source:** PRD Express Path (`.planning/imports/skilllayer-demo-qa-prd.md`)

<domain>
## Phase Boundary

This phase proves the SkillLayer brand rollout against the original demo problem: a customer should not read the first few seconds as "Onyx with SkillLayer on top." It is an evidence and readiness phase, not an implementation phase for new product behavior.

It consumes Phase 08 brand foundation and Phase 09 theme/chrome implementation. It produces executable QA checks, screenshot evidence, leakage evidence, a compact demo kit, and a recorded confused-user gate.
</domain>

<decisions>
## Implementation Decisions

### Evidence-first QA
- Use real generated-skill surfaces where available, preferably current `refund_eligibility` or the newest generated skill visible in the local stack.
- Do not create fake generated skills or fake catalog breadth just to improve screenshots.
- Save before/after evidence and demo kit outputs under `.planning/qa/skilllayer-brand/`, not as product fixtures.
- Browser evidence is source-backed only when the report ties the target URL to the current checked-out commit with server process/container provenance and source-observed browser proof. Stale Docker/nginx/static output blocks readiness.

### Canonical demo flow
- Browser opens with SkillLayer favicon and `SkillLayer` title.
- Login/auth screen shows SkillLayer identity.
- App shell opens with SkillLayer sidebar/header identity.
- User opens `/app/skills`.
- User opens one real generated skill detail.
- Technical Onyx disclosure appears only in an allowlisted context.

### Required screenshot/evidence set
- Login.
- App shell expanded.
- App shell collapsed.
- `/app/skills`.
- One real skill detail ready state.
- One blocked or stale generated-skill state.
- Admin theme preview.
- Admin add-connector.
- One empty/error state.
- Logo sheet, favicon preview, light/dark app shell screenshots, trust-packet detail screenshot, two-line demo opener, technical Onyx disclosure line, and before/after comparison.

### Confused-user gate
- Ask: `Does this still feel like Onyx with SkillLayer on top?`
- The answer should come from the stakeholder who raised the original concern; if unavailable, use a product/design reviewer who did not implement the phase and record the substitution.
- Accepted values are `yes`, `no`, `unclear`, and `unavailable`.
- Record reviewer name/role, date, evidence link, screenshot context, answer, and notes.
- `yes`, `unclear`, `unavailable`, missing reviewer, or missing evidence link blocks readiness and sends the work back to Phase 09 theme/identity iteration.
- `no` allows readiness only when static/unit/browser/visual/source-backed evidence is green.

### the agent's Discretion
- The executor may choose exact artifact filenames and whether screenshots are produced by Playwright or an existing visual helper, but the artifact index must point to each required evidence item and the gate answer.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before implementation.**

### Project and frontend rules
- `AGENTS.md` - project rules, local QA login guidance, Playwright guidance, and planning constraints.
- `web/AGENTS.md` - frontend standards and visual quality constraints.

### Phase source material
- `.planning/imports/skilllayer-demo-qa-prd.md` - locked PRD and committed import of the approved brand direction, engineering review notes, assignment gate, and T6-T8 mapping.
- `.planning/phases/08-skilllayer-brand-foundation/08-PLAN.md` - brand foundation dependency.
- `.planning/phases/09-skilllayer-theme-and-primary-chrome/09-PLAN.md` - theme/chrome dependency.
- `.planning/ROADMAP.md` - Phase 10 scope, non-goals, acceptance criteria, and dependencies.

### QA and browser surfaces
- `web/tests/e2e/skilllayer-brand.spec.ts` - expected Phase 09 brand smoke.
- `web/tests/e2e/skilllayer-brand-visual.spec.ts` - planned visual matrix target.
- `web/tests/e2e/skilllayer-trust-packet.spec.ts` - existing generated-skill reviewer flow patterns.
- `web/tests/e2e/fixtures/trustPacket.ts` - real/fixture-backed generated-skill states for ready, blocked, stale, and validation cases.
- `web/tests/e2e/utils/visualRegression.ts` - planned visual regression utility target if introduced.
- `.planning/qa/skilllayer-brand/` - repo-relative QA report, screenshot index, command log, and demo-kit output location.
</canonical_refs>

<specifics>
## Specific Ideas

- Create a demo readiness report under `.planning/qa/skilllayer-brand/` with links to screenshots and command results.
- Add or run `brand:assets:check`, `brand:leakage:check`, focused Jest suites, `npm run types:check`, Playwright brand smoke, and Playwright visual matrix with `VISUAL_REGRESSION=true`.
- Use the seeded admin QA account from `AGENTS.md`: `admin_user@example.com` / `TestPassword123!`.
- If `localhost:3000` is stale Docker output or unhealthy, record the exact blocker and do not mark browser evidence green from screenshots of the wrong checkout.
- `curl -I` is not source-backed proof by itself; record current branch/commit, dirty state, server URL, process/container provenance, and browser-observed source signals.
- Before/after artifact must include the original Onyx leakage evidence if no accepted before artifact already exists.
- Manual confused-user answer is a readiness gate; do not auto-pass it and do not treat unclear/unavailable as pass.
</specifics>

<deferred>
## Deferred Ideas

- Website, deck, marketing page, or external campaign assets.
- Fake skills or seeded fake catalog breadth.
- Runtime trust-packet import/use readiness.
- Removing allowed technical Onyx disclosures from admin/docs/deployment contexts.
- Code changes to trust-packet generation, GitHub review, import, activation, or sandbox push.
</deferred>

---

*Phase: 10-skilllayer-demo-qa-and-readiness*
*Context gathered: 2026-05-27 via PRD Express Path*
