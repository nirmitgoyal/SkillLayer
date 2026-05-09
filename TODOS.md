# TODOS

## Lead Qualification

### Bootstrap Uppercase SkillLayer Before Validator Work

**What:** Add the fresh repo foundation before implementing the lead-qualification validator.

**Why:** The validator needs a stable way to run, typecheck, test, and pass CI before customer-artifact behavior can be trusted.

**Context:** `/plan-eng-review` resolved D2 as bootstrapping uppercase `/Users/nirmit/Codebases/SkillLayer` first, not implementing inside lowercase `skill_layer`. The bootstrap should add Node 24, npm 11, TypeScript, Vitest, `validate:lead-qualification`, `typecheck`, `test`, focused synthetic fixtures, and a CI gate before validator behavior lands.

**Effort:** S
**Priority:** P1
**Depends on:** None

### University Living Callable API Adapter Graduation Criteria

**What:** Define the post-approval path for graduating `Lead_Qualification_Skill_v0.1` from a validated private folder into a callable API adapter.

**Why:** The University Living v0.1 proof stays folder-first, but the runtime enforcement path should be reopened only when there is approved artifact proof and explicit buyer pull.

**Context:** Keep v0.1 centered on customer approval, validation, measurement, and implementation handoff. Reopen the callable API adapter only if the folder reaches `artifact_approved`, University Living identifies an implementation owner, chat/voice platform access is confirmed, and Shailendra asks for runtime enforcement or a pilot implementation path.

**Effort:** M
**Priority:** P2
**Depends on:** Approved `Lead_Qualification_Skill_v0.1`, confirmed chat/voice platform access, implementation owner, and explicit buyer request for runtime enforcement.

### Lead Qualification Contract Pass Before Validator Logic

**What:** Lock the validator schemas, status gates, report contract, content-lock semantics, path-boundary rules, and fixture families before implementing domain validation behavior.

**Why:** The folder-first premise remains unchanged, but `/autoplan` Phase 3 found that the current plan has conflicting report/content-lock semantics and underspecified scenario and contract registries. If implementation starts without this pass, engineers can build a validator that is technically read-only but nondeterministic, unsafe around local paths, or impossible to test cleanly.

**Context:** Use `src/lead-qualification/` for reusable contracts and validator modules, with `scripts/lead-qualification/validate.ts` as the thin CLI wrapper. The contract pass should define `universities`, `room_types`, `budget_rules`, `handoffs`, `ambiguous_inputs`, `measurement_labels`, scenario `channel`, `class_tags`, `parity_group_id`, source summary IDs, closed `ErrorCode` and `CheckId` registries, JSON-only stdout, stderr/`--human` summary behavior, report truncation, and symlink/realpath/non-regular/tracked-folder rejection rules.

**Effort:** S
**Priority:** P1
**Depends on:** Bootstrap Uppercase SkillLayer Before Validator Work

### Lead Qualification Validator Quickstart And DX Docs

**What:** Add the root README quickstart, valid fixture hello-world path, validator docs, error-code docs, folder-format docs, fixture docs, and schema migration policy.

**Why:** `/autoplan` Phase 3.5 found that a new developer currently cannot reach a passing validation report in under five minutes. The validator needs a copy-paste local path before customer folders or private data are involved.

**Context:** The target quickstart should prove this path from a fresh checkout: `npm ci`, `npm run typecheck`, `npm test`, and `npm run validate:lead-qualification -- fixtures/lead-qualification/valid`. Default stdout must be JSON-only; human output belongs on stderr or behind `--human`. Every error needs `error_code`, `check_id`, `problem`, `why` or `cause`, `fix`, and `docs_url`.

**Effort:** S
**Priority:** P1
**Depends on:** Bootstrap Uppercase SkillLayer Before Validator Work; Lead Qualification Contract Pass Before Validator Logic
