# TODOS

## Lead Qualification

### Skills Tab Design System Contract

**What:** Promote the Skills tab design rules into a repo root `DESIGN.md` contract before visual QA.

**Why:** The implementation plan now depends on precise status language, names-only privacy rules, responsive behavior, and copy restrictions that should not live only inside one reviewed plan.

**Context:** Keep the dark operator workspace if it still fits, but the first screen is now a focused Skills tab: skill name first, update status second, safe failure/retry states only when needed. The UI must never render raw CRM data, raw skill files, raw diffs, private repo names, PR numbers, branch names, SHAs, or tool-specific downstream names.

**Effort:** S
**Priority:** P1
**Depends on:** SkillLayer workspace shell and the PR-backed Skills tab plan.

### Broaden PII And Input-Bound Fixtures

**What:** Add planned unsafe-data and input-bound fixtures for passport, visa, application IDs, WhatsApp handles, invalid UTF-8, line length, JSON depth, and broader false-positive cases.

**Why:** The current scanner covers the obvious high-risk patterns, but private PR workflows need representative regression fixtures for the remaining planned customer-data classes.

**Context:** Add these as synthetic fixtures and tests only. Do not introduce real customer samples.

**Effort:** M
**Priority:** P1
**Depends on:** None

### CLI Help And Output Flags

**What:** Add explicit `--help`, `--json`, and `--human` CLI behavior if those remain in accepted DX scope.

**Why:** The current CLI is JSON-first and stderr-summary based. Explicit flags would make automation and human use clearer if the interface grows.

**Context:** Do not add flags unless the expected behavior is locked; keep stdout parseable by default.

**Effort:** S
**Priority:** P2
**Depends on:** CLI interface decision.

### University Living Callable API Adapter Graduation Criteria

**What:** Define the post-PR path for graduating `lead-qualification-skill` from a validated private folder into a callable API adapter.

**Why:** The University Living v0.1 proof stays folder-first, but the runtime enforcement path should be reopened only when there is private-repo PR proof and explicit buyer pull.

**Context:** Keep v0.1 centered on private-repo skill updates, validation, measurement, and implementation handoff. Reopen the callable API adapter only if the private PR flow is used successfully, University Living identifies an implementation owner, chat/voice platform access is confirmed, and Shailendra asks for runtime enforcement or a pilot implementation path.

**Effort:** M
**Priority:** P2
**Depends on:** Updated `lead-qualification-skill` private repo PR, confirmed chat/voice platform access, implementation owner, and explicit buyer request for runtime enforcement.

### In-Place Budget Update Graduation Criteria

**What:** Define when the budget-change compiler may graduate from staging-only output to an explicit `--in-place` write mode.

**Why:** The Phase 2 engineering review intentionally kept the first compiler pass staging-only so customer folders are never mutated before the staged diff, validator status, and private PR workflow are trusted.

**Context:** Reopen this only after the staging compiler can produce deterministic summaries, OS-temp staged folders, refreshed content locks, no PII leaks, and a clear private-repo owner decision for replacing `skill_contract.json`, `scenarios.json`, and `approval.md` through a PR.

**Effort:** M
**Priority:** P2
**Depends on:** Staging-only budget-change compiler, private repo owner, and repeated clean staged-folder validation.

### Scenario Prose Mutation Graduation Criteria

**What:** Decide whether the compiler should ever update `scenarios.json` prose automatically when a budget-rule label changes.

**Why:** The first compiler pass should identify affected scenarios and require human review instead of rewriting scenario summaries, but exact-match prose replacement may become useful after the review loop is trusted.

**Context:** If reopened, require ambiguity tests, exactly-once match tests, unchanged-ID tests, and no-echo report tests before enabling automatic scenario prose mutation.

**Effort:** S
**Priority:** P2
**Depends on:** Staging-only budget-change compiler and buyer feedback on affected-scenario review output.

## Completed

### Skill PR Update Contract Fixture And Prototype

**What:** Added the repo-owned `skilllayer_skill_update_pr.v0.1` Zod schema, synthetic budget-rule skill update fixture path, package validation tests, and a clean Skills tab prototype showing updated skill names only.

**Why:** The GitHub PR-backed flow needed a tested data contract before SkillLayer could safely create private repo PRs and show update status in-product.

**Context:** The committed proof keeps PR numbers, observed PR head SHAs, package names, repo names, and raw folder contents out of the public Skills tab read model. `Lead_Qualification_Skill` remains the display label and `lead-qualification-skill` remains the Agent Skills-compatible package name.

**Completed:** 2026-05-12

### Skills Tab Responsive And Accessibility QA Checklist

**What:** Added the Skills tab QA checklist and e2e coverage for desktop, tablet, mobile, polling status, slow API loading, and horizontal-scroll avoidance.

**Why:** Updated skill names and update status must remain visible and recoverable across viewports and assistive technology paths.

**Context:** The QA path now has a committed docs checklist plus Playwright coverage for the names-only Skills tab.

**Completed:** 2026-05-12

### Private GitHub PR Integration Graduation Criteria

**What:** Defined when the local fake-GitHub proof graduates into real private GitHub App installation, hosted persistence, customer access, and customer-demo deployment.

**Why:** Milestone 2 proves local private-repo PR creation/status plus a safe Skills tab. Real GitHub credentials, webhook secrets, hosted persistence, and customer access still add security, migration, and ownership concerns.

**Context:** The graduation gates live in the PR-backed skills flow docs and keep the current branch scoped to the fake adapter/local proof.

**Completed:** 2026-05-12

### PR Update Status Ladder

**What:** Implemented PR-backed update states for validation, PR creation, PR updates, sync failure, closed PRs, and merged PRs, with product-safe public labels.

**Why:** The product should say exactly what SkillLayer observed without exposing GitHub mechanics in the Skills tab.

**Context:** Internal records can still store PR lifecycle states. Public Skills rows expose only safe update status labels.

**Completed:** 2026-05-12

### Docs And Smoke Path

**What:** Replaced active Milestone 2 approval/export documentation with the GitHub PR-backed Skills flow, added the names-only Skills tab QA checklist, documented Agent Skills folder/ZIP package shape, and added a local fake-GitHub smoke path.

**Why:** Milestone 2 now proves private-repo PR creation/status plus a safe Skills tab, not in-product Manager approval or `skill_approval_artifact.v0` export.

**Context:** Active docs use one synthetic private repo namespace, `skilllayer-synthetic/private-skills`. User review, edits, commits, and pushes happen outside SkillLayer in GitHub or local Git tooling. SkillLayer shows names/status only in the Skills tab.

**Completed:** 2026-05-12

### Advanced Path Safety Coverage

**What:** Add hardlink-specific policy, FIFO/socket/device nonblocking rejection coverage, and deeper path-boundary tests for hostile local filesystem shapes.

**Why:** The validator already rejects symlinks, non-regular files after open, and symlink swaps, but special filesystem nodes can still create awkward local behavior if tests do not pin the intended failure mode.

**Context:** Keep the v0.1 read-only folder validator safe for local customer artifacts. Prefer explicit nonblocking checks and focused tests over relying on platform-specific open behavior.

**Effort:** S
**Priority:** P1
**Depends on:** None

**Completed:** v0.1.2.0 (2026-05-10)

### Bootstrap Uppercase SkillLayer Before Validator Work

**What:** Add the fresh repo foundation before implementing the lead-qualification validator.

**Why:** The validator needs a stable way to run, typecheck, test, and pass CI before customer-artifact behavior can be trusted.

**Context:** `/plan-eng-review` resolved D2 as bootstrapping the uppercase `SkillLayer` checkout first, not implementing inside lowercase `skill_layer`. The bootstrap should add Node 24, npm 11, TypeScript, Vitest, `validate:lead-qualification`, `typecheck`, `test`, focused synthetic fixtures, and a CI gate before validator behavior lands.

**Effort:** S
**Priority:** P1
**Depends on:** None

**Completed:** v0.1.1.0 (2026-05-09)

### Lead Qualification Contract Pass Before Validator Logic

**What:** Lock the validator schemas, status gates, report contract, content-lock semantics, path-boundary rules, and fixture families before implementing domain validation behavior.

**Why:** The folder-first premise remains unchanged, but `/autoplan` Phase 3 found that the current plan has conflicting report/content-lock semantics and underspecified scenario and contract registries. If implementation starts without this pass, engineers can build a validator that is technically read-only but nondeterministic, unsafe around local paths, or impossible to test cleanly.

**Context:** Use `src/lead-qualification/` for reusable contracts and validator modules, with `scripts/lead-qualification/validate.ts` as the thin CLI wrapper. The contract pass should define `universities`, `room_types`, `budget_rules`, `handoffs`, `ambiguous_inputs`, `measurement_labels`, scenario `channel`, `class_tags`, `parity_group_id`, source summary IDs, closed `ErrorCode` and `CheckId` registries, JSON-only stdout, stderr/`--human` summary behavior, report truncation, and symlink/realpath/non-regular/tracked-folder rejection rules.

**Effort:** S
**Priority:** P1
**Depends on:** Bootstrap Uppercase SkillLayer Before Validator Work

**Completed:** v0.1.1.0 (2026-05-09)

### Lead Qualification Validator Quickstart And DX Docs

**What:** Add the root README quickstart, valid fixture hello-world path, validator docs, error-code docs, folder-format docs, fixture docs, and schema migration policy.

**Why:** `/autoplan` Phase 3.5 found that a new developer currently cannot reach a passing validation report in under five minutes. The validator needs a copy-paste local path before customer folders or private data are involved.

**Context:** The target quickstart should prove this path from a fresh checkout: `npm ci`, `npm run typecheck`, `npm test`, and `npm run validate:lead-qualification -- fixtures/lead-qualification/valid`. Default stdout must be JSON-only; human output belongs on stderr or behind `--human`. Every error needs `error_code`, `check_id`, `problem`, `why` or `cause`, `fix`, and `docs_url`.

**Effort:** S
**Priority:** P1
**Depends on:** Bootstrap Uppercase SkillLayer Before Validator Work; Lead Qualification Contract Pass Before Validator Logic

**Completed:** v0.1.1.0 (2026-05-09)
