# Phase 6: Reviewed/Import Runtime Lock and End-to-End Contract Tests - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 6 planning only after Phases 1 through 5 have produced the required persisted source, generation, publish, and projection state

<domain>
## Phase Boundary

Phase 6 proves the V2 trust boundary for `send_discount_offer`: chat-created artifacts remain reviewable draft output until server-side reviewed/import verification proves the PR, source, head, checks, blockers, and runtime owner are acceptable.

This phase must not reopen decisions already locked by the May 22 GStack SPEC, `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`, or earlier phase contexts: home chat remains the authoring entry point, `send_discount_offer` remains the only V2 wedge, explicit approved Slack `#marketing` messages or approved bundle IDs remain required, GitHub PR review remains mandatory, `/app/skills` remains read-only, generated artifacts target `parthgupta812/Skills`, and runtime use remains locked until reviewed/import verification passes.

The remaining code-affecting ambiguity for Phase 6 is not product scope. It is how to implement the reviewed/import gate without trusting client-submitted outcome fields or stale projection rows, while keeping the current trust-packet module boundaries intact.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D6-01:** Implement the reviewed/import gate as server-side verification, not as acceptance of a posted outcome record. A request may identify the skill, source bundle, generation run, PR, or candidate outcome, but the server must derive or verify the decisive facts from trusted persisted state and current GitHub/check evidence.
- **D6-02:** The gate must verify all of these before runtime import eligibility can be recorded: `skill_slug`, `source_bundle_hash`, approved source snapshot state, generation success, artifact validation, publish result, safe PR URL, target repo, PR head SHA, exact-head validation SHA, GitHub review/merge state, blocker state, runtime profile, and runtime owner.
- **D6-03:** For V2, `send_discount_offer` requires the `whatsapp` runtime profile. Existing `refund_eligibility`/`elevenlabs` behavior may remain as a regression path, but no Phase 6 code may hard-code `elevenlabs` or `swish` as the only valid reviewed/import values.
- **D6-04:** Runtime lock is dominant in every user-visible state until reviewed/import verification succeeds. `queued`, `generating`, `validation passed`, `PR created`, `PR updated`, `CI passed`, or `/app/skills` `ready` for review must not imply install, activation, sandbox push, WhatsApp-agent availability, or automatic execution.
- **D6-05:** Phase 6 may record an import-eligibility gate row after verification. It must not create or mutate installable `Skill` rows, push files to a sandbox, activate a runtime, or invoke a WhatsApp agent unless a pre-existing runtime path already exists and is explicitly guarded by the same verified gate.
- **D6-06:** The first V2 success metric record may be written from trusted lifecycle timestamps: source accepted, generation queued, draft PR opened, reviewer decision/merge observed, reviewed/import gate passed, first blocker observed, and safe update cycle observed. Metrics must not become an approval input.
- **D6-07:** Contract tests are part of the phase deliverable. The phase is not complete if it only implements the gate without proving authorized success, unauthorized no-side-effect behavior, forged evidence rejection, stale projection rejection, and runtime-lock UI behavior.

### Out-of-Scope Temptations
- **D6-08:** Do not implement broad Slack search, workflow mining, source ranking, automatic campaign discovery, or source approval UI. Phase 6 consumes source state produced by prior phases.
- **D6-09:** Do not add a new `/app/skills` authoring, approval, merge, import, or runtime-control UI. `/app/skills` may display reviewed/import eligibility and runtime lock status only.
- **D6-10:** Do not add product-specific fields to central chat request models or move authoring state into chat history. Phase 6 verifies persisted trust-packet state.
- **D6-11:** Do not make projection cache freshness a trust substitute. Projection rows are display/read-model state; stale or slug-only projection data must never authorize runtime import.
- **D6-12:** Do not collapse source approver, business approver, technical reviewer, runtime owner, and import actor into a single GitHub reviewer or API caller.
- **D6-13:** Do not generalize into a multi-runtime plugin framework. Phase 6 needs typed runtime metadata for `whatsapp` plus existing regression support, not a broad runtime platform.
- **D6-14:** Do not treat a successful Phase 6 gate as proof that the WhatsApp agent has executed the skill. The gate proves eligibility; execution remains outside V2 unless a separately guarded runtime path exists.

### File and Module Boundaries
- **D6-15:** Primary domain logic belongs in `backend/onyx/skills/trust_packet/pilot_outcome.py` or a narrowly named sibling such as `reviewed_import.py`. If a new module is added, keep compatibility wrappers for existing pilot-outcome callers until tests are updated.
- **D6-16:** Persistence operations belong in `backend/onyx/db/trust_packet_pilot_outcome.py` or a new DB helper under `backend/onyx/db/`. Service/domain modules must not issue SQL directly.
- **D6-17:** API changes belong in `backend/onyx/server/features/trust_packet/api.py`. New FastAPI routes must use typed return annotations and must not use `response_model`.
- **D6-18:** Projection changes belong in `backend/onyx/skills/trust_packet/projection.py`, `backend/onyx/db/trust_packet_projection.py`, `web/src/lib/trustPacket`, and `web/src/sections/skilllayer`. Keep `/app/skills` read-only and keep source/run identity available when multiple bundles exist.
- **D6-19:** If current generated artifact validation or PR rendering lacks `send_discount_offer` runtime-lock details, narrow supporting changes may touch `backend/onyx/skills/trust_packet/schema.py`, `validator.py`, `github_artifacts.py`, and `artifacts.py`. Do not rework Phase 2 writer semantics here.
- **D6-20:** GitHub evidence verification belongs around `backend/onyx/skills/trust_packet/github_publisher.py` or a narrow verifier helper under `backend/onyx/skills/trust_packet/`. Do not put GitHub API calls in frontend code or DB helper modules.
- **D6-21:** Permission dependencies and auth checks belong in the API/service boundary using existing permission patterns. If a dedicated skill-authoring/import permission is added, update `backend/onyx/auth/permissions.py`, persistence/enums as needed, and tests in the same phase.
- **D6-22:** Frontend Phase 6 work must stay in `web/src/lib/trustPacket`, `web/src/sections/skilllayer`, and relevant tests. Do not import new UI from `web/src/components`; use Opal and existing section components.

### Permission and Trust Boundaries
- **D6-23:** Only admin, curator, or an explicit dedicated skill-authoring/import permission may request reviewed/import verification. Basic users must not create pilot outcome rows, reviewed/import gate rows, installable skills, runtime artifacts, or projection mutations.
- **D6-24:** The API caller is not the runtime owner by default. Runtime owner must be present in trusted authoring/runtime metadata and must match the runtime profile being verified.
- **D6-25:** GitHub review or merge may satisfy technical review only when the server verifies the review/merge state for the expected PR/head. It never implies source approval, business approval, runtime ownership, or disclosure approval.
- **D6-26:** Client-submitted `reviewer_email`, `reviewer_decision`, `github_merge_state`, `check_status`, `runtime_test_status`, `runtime_test_owner`, `pr_head_sha`, or `validated_head_sha` are hints at most. They cannot be the decisive evidence for eligibility.
- **D6-27:** Projection `is_ready` means ready for review, not runtime-ready. If Phase 6 needs a runtime-eligibility status, represent it as a separate gate/result field or explicit runtime-lock copy rather than overloading `ReadinessStatus.READY`.
- **D6-28:** A reviewed/import gate is keyed by at least `skill_slug` plus `source_bundle_hash`, and should include generation run or PR identity when available. Slug-only eligibility is unsafe when multiple source bundles exist for `send_discount_offer`.
- **D6-29:** Reviewed/import verification must be idempotent for the same verified evidence and must not overwrite a previous gate with weaker or stale evidence.

### Source, Generation, Publish, and Projection Failure Modes
- **D6-30:** Source evidence must block verification when the source snapshot is missing, wrong-skill, wrong-hash, revoked, deleted, inaccessible, drifted without reapproval, unsafe, conflicted, broad-channel-derived, missing approver, missing allowed scope, or missing disclosure status.
- **D6-31:** Generation evidence must block verification when the run is missing, still queued/running, cancelled, failed, deadline exceeded, superseded by a newer run for the same source bundle, tied to a different source hash, missing artifacts, invalid against the trust-packet validator, missing `whatsapp` runtime profile, missing runtime owner, contains unresolved blockers, or contains runtime `SKILL.md` citations or unsafe disclosure.
- **D6-32:** Publish evidence must block verification when no safe PR exists, the PR targets any repo other than `parthgupta812/Skills`, the PR URL is unsafe, GitHub permission is denied, the app is uninstalled, Actions are disabled, the PR is inaccessible, the repo moved, the branch was deleted, the PR is closed without merge, the PR is stale, the exact-head check is stale or failed, the current head differs from the validated head, or rate limiting prevents verification.
- **D6-33:** Review evidence must block verification when no verified technical review/merge exists for the expected PR/head, the PR remains draft/open without the required review state, review was for a stale head, reviewer identity is unavailable when required, or source/business/runtime roles are missing.
- **D6-34:** Projection must block or display runtime lock when the cache is stale, projection build fails, projection identity does not match the verified source/run/PR, publish state and generation state disagree, source-bundle/run identity is missing from status links, or a slug-only lookup could show the wrong draft.
- **D6-35:** Forged request bodies must fail closed. Tests must prove that posting "merged", "passed", matching SHAs, or a runtime owner in the request cannot create a gate unless trusted server-side evidence agrees.
- **D6-36:** If Phase 6 uses an LLM for evidence extraction, decision classification, or summary generation, every call must use an explicit `LLMFlow` value and tests must prove no fallback to `UNTAGGED_INVOKE` or `UNTAGGED_STREAM`. Preferred Phase 6 gate verification is deterministic and uses no LLM.

### Exact Verification Expectations
- **D6-37:** Required backend unit verification starts with:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_pilot_outcome.py backend/tests/unit/onyx/server/features/trust_packet/test_pilot_outcome_api.py`
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_projection.py backend/tests/unit/onyx/skills/trust_packet/test_status_and_errors.py`
- **D6-38:** If reviewed/import gate logic is split into a new module, add focused unit tests for verified success, wrong runtime profile, missing runtime owner, stale head, failed check, source mismatch, blocker state, forged evidence, and idempotency.
- **D6-39:** Required DB verification when gate persistence changes:
  - `python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/db/test_trust_packet_pilot_outcome.py backend/tests/external_dependency_unit/db/test_trust_packet_projection.py`
- **D6-40:** Required integration/API verification:
  - `python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration/tests/skills/test_trust_packet_pilot_outcome_api.py backend/tests/integration/tests/skills/test_trust_packet_projection_api.py`
  - Add or update integration coverage proving unauthorized users cannot record outcomes/gates and forged request bodies cannot bypass server-side evidence checks.
- **D6-41:** Required cross-service contract verification must cover the V2 happy path and blocked paths through the frontend API boundary: authorized queued generation, unauthorized no-side-effect denial, source rejected, validation failed, publish blocked, stale head, PR ready for review, projection failed, and runtime locked.
- **D6-42:** Required Playwright verification:
  - `npx playwright test web/tests/e2e/skilllayer-trust-packet.spec.ts`
  - The test must cover `/app/skills/send_discount_offer` runtime lock, source summary, behavior fields, stale/blocked states, safe PR action behavior, and mobile overflow.
- **D6-43:** If frontend projection types or copy change, also run focused Jest/component tests under `web/src/lib/trustPacket` and `web/src/sections/skilllayer`.
- **D6-44:** If any LLM call is added, run focused tracing/eval tests proving explicit `LLMFlow` instrumentation and no untagged fallback span.
- **D6-45:** Before Phase 6 planning or coding starts, verify that Phase 5 exported the durable identity fields and lookup support Phase 6 depends on: projection cache persists `generation_run_id` and `source_bundle_hash`, projection APIs support source-bundle-aware lookups, and `/app/skills/send_discount_offer` handles `source_bundle_hash` and `run_id` query params. If any piece is missing, block Phase 6 or add explicit backfill tasks before implementing the reviewed/import gate.
- **D6-46:** Documentation-only verification for this context file is `git diff --check` plus a status review confirming this task added only the Phase 6 context artifact.

### Agent Discretion
- **D6-47:** Downstream agents may choose exact class/helper names, but the concepts must remain recognizable as verified reviewed/import evidence, runtime eligibility gate, runtime lock projection, and cross-service contract tests.
- **D6-48:** Downstream agents may preserve the existing `PilotOutcomeEvidence` API as a compatibility wrapper, but the V2 gate must not remain Swish/ElevenLabs-specific or request-body-trusting.
- **D6-49:** If Phases 4 or 5 have not yet added durable run/source identity links, Phase 6 must either add the missing identity plumbing or block on updating Phase 5 context. Do not paper over the ambiguity with slug-only lookups.
- **D6-50:** If implementation discovers that current GitHub verification is unavailable in the local environment, use mocked verifier contracts for tests and fail closed at runtime when current evidence cannot be verified.
- **D6-51:** If a real implementation conflict appears between this context and the T0 gate record, the T0 gate record wins. Update this context before coding further.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing Phase 6.**

### GStack Source Artifacts
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 premise, runtime lock, projection boundary, reviewed/import gate, and non-goals.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - `send_discount_offer` decision rules, PR rejection reasons, runtime profile language, and source-bundle blocker.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - required Phase 6 API, integration, Playwright, and tracing coverage.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - ENG-T6 is the direct Phase 6 reviewed/import gate task; ENG-T5 and ENG-T8 constrain durable state and tracing.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - DX-T4 and DX-T6 constrain source/run identity links and measurement.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - DESIGN-T3 through DESIGN-T5 constrain projection state, reviewer details, and runtime-lock copy.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - CEO-T2 and CEO-T4 constrain role separation and pilot-gate metrics.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level decisions and constraints.
- `.planning/REQUIREMENTS.md` - CTP-RUN-01 through CTP-RUN-07 are the Phase 6 requirement set.
- `.planning/ROADMAP.md` - Phase 6 goal, deliverables, acceptance criteria, tests, and dependencies.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 answers for source, role, repo, branch, disclosure, duplicate PR, and runtime lock.
- `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md` - prior T0 context and failure-mode inventory.
- `.planning/phases/02-generalized-draft-artifact-spec-and-writer/02-CONTEXT.md` - writer/runtime profile context.
- `.planning/phases/03-explicit-slack-source-bundle-intake/03-CONTEXT.md` - source identity, source hash, and source failure-mode context.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `web/AGENTS.md` - frontend component, Opal, and `/web` standards.
- `.planning/codebase/ARCHITECTURE.md` - Onyx architecture and layer boundaries.
- `.planning/codebase/CONVENTIONS.md` - backend/frontend coding conventions, error handling, DB boundaries, and FastAPI rules.
- `.planning/codebase/TESTING.md` - test tiers, fixtures, and command patterns.
- `CONTRIBUTING.md` - engineering best practices and review expectations.

### Existing Code
- `backend/onyx/skills/trust_packet/pilot_outcome.py` - current reviewed/import gate model; currently refund/ElevenLabs-specific and must be generalized or wrapped.
- `backend/onyx/db/trust_packet_pilot_outcome.py` - current persistence helper for pilot outcomes and reviewed/import gate rows.
- `backend/onyx/server/features/trust_packet/api.py` - current trust-packet projection and pilot outcome API routes.
- `backend/onyx/skills/trust_packet/projection.py` - read-only reviewer projection builder and readiness mapping.
- `backend/onyx/db/trust_packet_projection.py` - projection cache persistence and projection input reconstruction.
- `backend/onyx/skills/trust_packet/github_publisher.py` and `github_artifacts.py` - safe PR URL, exact-head, publish state, and PR body behavior.
- `backend/onyx/skills/trust_packet/source_snapshot.py` and `backend/onyx/db/trust_packet_source_snapshot.py` - approved source evidence and source-bundle hash state.
- `backend/onyx/skills/trust_packet/jobs.py`, `generation.py`, and `backend/onyx/db/trust_packet_generation.py` - durable generation state and idempotency.
- `web/src/lib/trustPacket` and `web/src/sections/skilllayer` - frontend projection types, copy, detail page, status header, and tests.
- `backend/tests/unit/onyx/skills/trust_packet/test_pilot_outcome.py` and `backend/tests/integration/tests/skills/test_trust_packet_pilot_outcome_api.py` - current regression coverage for the gate.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `PilotOutcomeEvidence` already models PR URL, source bundle hash, PR head, validated head, check status, reviewer decision, merge state, blocker state, runtime profile, and runtime test fields. It needs to stop hard-coding `elevenlabs`/`swish` before it can support `send_discount_offer`.
- `assert_reviewed_import_allowed(...)` already checks merged review state, blockers, exact-head equality, check status, and runtime test status. Keep those fail-closed checks, but make the runtime profile/owner policy typed and skill-aware.
- `create_reviewed_import_gate(...)` already records a gate idempotently by skill/source hash and does not create a `Skill` row in existing tests. Preserve that no-install side effect.
- `TrustPacketProjectionInput` and `build_trust_packet_projection(...)` already separate generation status, publish state, safe PR URL, exact-head state, freshness, validation, and blockers.
- Frontend projection types already expose runtime profiles, readiness, PR state, freshness, and blockers. They need runtime-lock semantics that do not overload `ready` as runtime-ready.

### Existing Gaps Phase 6 Must Close
- Current reviewed/import gate can be reached through posted outcome evidence and does not independently verify source, generation, publish, and GitHub state.
- Current runtime gate is specific to `refund_eligibility`, `elevenlabs`, and `swish`; it does not support `send_discount_offer` plus `whatsapp`.
- Projection detail lookup is currently slug-based; if multiple source bundles exist, downstream status links need source-bundle/run identity or an explicit one-active-bundle policy.
- Existing projection copy says "ready for review"; Phase 6 must make sure runtime lock remains visible even when review readiness is green.
- Existing tests cover the old pilot gate but not the new forged-body, stale-projection, server-verified evidence, or `send_discount_offer` runtime-lock contract.

### Established Patterns
- Backend errors visible through APIs should use `OnyxError` or trust-packet error catalog helpers, not `HTTPException` or raw status codes.
- DB helpers live under `backend/onyx/db/`; service/domain modules call helpers rather than issuing SQL directly.
- New API routes should return typed values directly and avoid FastAPI `response_model`.
- Integration tests call through the frontend/API boundary where feasible and use existing integration fixtures instead of direct ad hoc user creation.
- Playwright tests should validate the real `/app/skills` projection behavior, including mobile overflow and disabled unsafe actions.
- Every LLM call requires explicit `LLMFlow`; Phase 6 should avoid LLMs for gate verification unless there is no deterministic alternative.

### Integration Points
- Phase 4 authoring permission must ensure unauthorized users cannot create any state that Phase 6 later treats as evidence.
- Phase 5 generation/publish/projection state must be complete enough for Phase 6 to verify status without trusting client bodies.
- Phase 6 verified gate may be consumed by a future import/install/activation path, but that path is not created by this context.

</code_context>

<specifics>
## Specific Phase 6 Locks

- Canonical V2 runtime profile for `send_discount_offer` is `whatsapp`.
- Runtime owner is required evidence and is distinct from chat author, source approver, business approver, technical reviewer, GitHub reviewer, and import actor.
- `ReadinessStatus.READY` means review-ready only. Runtime-ready requires a separate reviewed/import gate result.
- Verified gate identity must include `skill_slug` and `source_bundle_hash`; include generation run and PR identity when those are available from Phase 5.
- The gate records eligibility only after verification. It does not itself install, activate, sandbox-push, or execute the skill.
- The expected successful gate path is: approved source snapshot exists, generation succeeded, artifacts validate, publish succeeded to safe PR in `parthgupta812/Skills`, exact-head validation passed for current PR head, technical review/merge is verified, no blockers remain, runtime owner is present, and runtime profile is `whatsapp`.
- The expected failure path is a standard reviewer-safe blocked state with no import gate row and no runtime side effects.

</specifics>

<deferred>
## Deferred Ideas

- Actual WhatsApp-agent execution, sandbox push, runtime activation, or installable skill mutation beyond eligibility recording remains deferred unless separately specified and guarded by the verified gate.
- Broad source approval UI, Slack search/mining, workflow detection, marketing-system integration, multi-skill catalog, and fake future skill cards remain out of V2.
- Public SDK, standalone CLI, and hosted/customer-owned Onyx setup remain post-pilot.
- Friendly source-bundle aliases remain optional future UX; implementation identity stays source-bundle hash plus run/PR identity.

</deferred>

---

*Phase: 6-Reviewed/Import Runtime Lock and End-to-End Contract Tests*
*Context gathered: 2026-05-22*
