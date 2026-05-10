# TODOS

## Lead Qualification

### Broaden PII And Input-Bound Fixtures

**What:** Add planned unsafe-data and input-bound fixtures for passport, visa, application IDs, WhatsApp handles, invalid UTF-8, line length, JSON depth, and broader false-positive cases.

**Why:** The current scanner covers the obvious high-risk patterns, but approval workflows need representative regression fixtures for the remaining planned customer-data classes.

**Context:** Add these as synthetic fixtures and tests only. Do not introduce real customer samples.

**Effort:** M
**Priority:** P1
**Depends on:** None

### Approval Status Ladder

**What:** Decide and implement the post-draft approval states, including `needs_customer_review` and `artifact_approved` semantics.

**Why:** The current validator intentionally accepts only `draft`. The next approval workflow needs explicit state transitions before real approval handoff.

**Context:** Keep draft-only behavior until the customer review flow is agreed. New accepted states should come with content-lock and handoff tests.

**Effort:** M
**Priority:** P2
**Depends on:** Customer review workflow decision.

### CLI Help And Output Flags

**What:** Add explicit `--help`, `--json`, and `--human` CLI behavior if those remain in accepted DX scope.

**Why:** The current CLI is JSON-first and stderr-summary based. Explicit flags would make automation and human use clearer if the interface grows.

**Context:** Do not add flags unless the expected behavior is locked; keep stdout parseable by default.

**Effort:** S
**Priority:** P2
**Depends on:** CLI interface decision.

### University Living Callable API Adapter Graduation Criteria

**What:** Define the post-approval path for graduating `Lead_Qualification_Skill_v0.1` from a validated private folder into a callable API adapter.

**Why:** The University Living v0.1 proof stays folder-first, but the runtime enforcement path should be reopened only when there is approved artifact proof and explicit buyer pull.

**Context:** Keep v0.1 centered on customer approval, validation, measurement, and implementation handoff. Reopen the callable API adapter only if the folder reaches `artifact_approved`, University Living identifies an implementation owner, chat/voice platform access is confirmed, and Shailendra asks for runtime enforcement or a pilot implementation path.

**Effort:** M
**Priority:** P2
**Depends on:** Approved `Lead_Qualification_Skill_v0.1`, confirmed chat/voice platform access, implementation owner, and explicit buyer request for runtime enforcement.

### In-Place Budget Update Graduation Criteria

**What:** Define when the budget-change compiler may graduate from staging-only output to an explicit `--in-place` write mode.

**Why:** The Phase 2 engineering review intentionally kept the first compiler pass staging-only so customer folders are never mutated before the staged diff, validator status, and approval workflow are trusted.

**Context:** Reopen this only after the staging compiler can produce deterministic summaries, OS-temp staged folders, refreshed content locks, no PII leaks, and a clear owner decision for replacing `skill_contract.json`, `scenarios.json`, and `approval.md` in private customer folders.

**Effort:** M
**Priority:** P2
**Depends on:** Staging-only budget-change compiler, customer review owner, and repeated clean staged-folder validation.

### Scenario Prose Mutation Graduation Criteria

**What:** Decide whether the compiler should ever update `scenarios.json` prose automatically when a budget-rule label changes.

**Why:** The first compiler pass should identify affected scenarios and require human review instead of rewriting scenario summaries, but exact-match prose replacement may become useful after the review loop is trusted.

**Context:** If reopened, require ambiguity tests, exactly-once match tests, unchanged-ID tests, and no-echo report tests before enabling automatic scenario prose mutation.

**Effort:** S
**Priority:** P2
**Depends on:** Staging-only budget-change compiler and buyer feedback on affected-scenario review output.

## Completed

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
