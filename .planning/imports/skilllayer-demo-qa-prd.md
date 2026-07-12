# Phase 10 PRD: SkillLayer Demo QA And Readiness

## Source Inputs

- `AGENTS.md`
- `web/AGENTS.md`
- `.planning/PROJECT.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/08-skilllayer-brand-foundation/08-VALIDATION.md`
- `.planning/phases/09-skilllayer-theme-and-primary-chrome/09-VALIDATION.md`
- Committed SkillLayer assets under `web/public/skilllayer/`

## Outcome

The SkillLayer brand rollout is proven against the original demo problem: a customer should no longer read the product as "Onyx with SkillLayer on top" during the first few seconds. The phase produces executable QA checks, screenshot evidence, leakage evidence, and a small demo kit using real generated-skill surfaces.

## Issues to Address

- The design source had no generated mockup attached because the GStack design/browse binaries were unavailable during the office-hours session.
- A brand implementation can pass static checks while still failing the actual demo perception problem.
- The app needs proof across browser identity, login, app shell, `/app/skills`, skill detail, admin theme preview, connector/admin chrome, and empty/error states.
- Leakage checks need to distinguish forbidden customer-visible Onyx references from allowed technical disclosure references.
- QA must use real generated-skill surfaces where available and must not introduce fake skill breadth for screenshots.
- Browser QA must prove the target is serving the current checked-out commit, not stale Docker/nginx/static output.

## Important Notes

- The before/after artifact requested by the GStack assignment is a gate for broad rollout. If it has not already been captured before Phase 08 or 09 implementation starts, stop and capture/review it first.
- The canonical demo flow is: browser opens with SkillLayer favicon/title, login shows SkillLayer identity, app shell opens with SkillLayer sidebar/header, user opens `/app/skills`, user opens one real generated skill detail, and technical Onyx disclosure appears only in an allowlisted context.
- Preferred real generated skill details are the current `refund_eligibility` surface or the newest generated skill visible in the local stack.
- Source-backed proof requires branch, commit, dirty-state summary, server URL, process/container provenance, current-checkout launch or rebuild evidence, and browser-observed SkillLayer title/favicon/theme evidence.
- The confused-user check is a real acceptance gate. Ask exactly: `Does this still feel like Onyx with SkillLayer on top?`
- Accepted confused-user values are `yes`, `no`, `unclear`, and `unavailable`. `Yes`, `unclear`, `unavailable`, missing reviewer, or missing evidence link blocks readiness; `no` passes only when automated and source-backed evidence is green.
- Keep the demo kit in `.planning/qa/skilllayer-brand/`, not as implementation fixtures that create fake product data.

## Implementation Strategy

1. Capture the current pre-change Onyx leakage in sidebar/header/browser tab if no accepted before artifact exists.
2. Capture final SkillLayer screenshots for login, app shell expanded, app shell collapsed, `/app/skills`, one real skill detail ready state, one blocked or stale state, admin theme preview, admin add-connector, and one empty/error state.
3. Add or run Playwright brand smoke coverage for the canonical demo flow and no primary Onyx chrome.
4. Add or run Playwright screenshot/visual QA with `VISUAL_REGRESSION=true` for the required light/dark matrix.
5. Run the asset-drift check and path-scoped leakage check, documenting any allowlisted technical references.
6. Record demo kit outputs: logo sheet, favicon preview, light/dark app-shell screenshots, trust-packet detail screenshot, two-line demo opener, technical Onyx disclosure line, and before/after identity-leakage comparison.
7. Run the confused-user check with the stakeholder who raised the original concern, or a non-implementing product/design reviewer if unavailable. Record reviewer name/role, date, evidence link, screenshot context, answer, and notes.

## Acceptance Criteria

1. The first five seconds of the demo show SkillLayer identity in browser title, favicon, login/auth, sidebar/header, and visible app shell.
2. The demo path does not show Onyx logo, Onyx favicon, Onyx title, Danswer copy, default Onyx logo assets, or `Powered by Onyx` primary chrome.
3. `/app/skills` and skill detail screenshots use real generated-skill state and preserve readable readiness, source, tests, blocker, and PR status hierarchy.
4. Light and dark screenshots pass visual QA for login/auth, app shell, skills index, skill detail, admin theme preview, admin add-connector, and one empty/error state.
5. Asset drift and leakage checks are executable and pass, with explicit allowlisted technical references only.
6. The demo kit includes the requested before/after artifact and a clear technical disclosure line for Onyx as indexing/retrieval substrate.
7. The report proves the browser target is source-backed for the current checked-out commit; stale or unproven browser evidence blocks readiness.
8. The confused-user check is recorded with reviewer and evidence context. If the answer is yes, unclear, or unavailable, readiness is blocked.

## Tests

- `brand:assets:check` or equivalent asset drift check.
- Path-scoped SkillLayer leakage check with explicit allowlist entries for backend/package/deployment/migration/connector references, planning/docs/history references, negative or compatibility tests/fixtures, admin/about/deployment technical disclosures, and non-rendered compatibility exports.
- Focused Jest suites for brand helpers, metadata, logo, and status token separation.
- `npm run types:check` for the web app.
- Playwright brand smoke for title/favicon, login identity, expanded/collapsed app shell, `/app/skills`, skill detail, and no primary Onyx chrome.
- Playwright screenshot matrix with `VISUAL_REGRESSION=true`.
- Manual demo review with the user who noticed the Onyx leakage.

## Non-goals

- Do not ship fake generated skills only to make screenshots look full.
- Do not add website, deck, or marketing-page scope unless separately requested.
- Do not treat screenshot success as proof of trust-packet runtime readiness.
- Do not remove allowed technical Onyx disclosures from admin/docs/deployment contexts.
