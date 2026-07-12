# Phase 5: Typed State, Generation Enqueue, Publish, and Projection Wiring - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 5 planning only after Phase 1 through Phase 4 contracts remain authoritative preconditions

<domain>
## Phase Boundary

Phase 5 wires the already-gated `send_discount_offer` authoring request into the trust-packet lifecycle. It reuses source snapshots, generation runs, Celery, artifact writing, GitHub publishing, and projection cache state to create or update a reviewable draft PR and show read-only status.

Phase 5 must not reopen decisions already locked by the May 22 GStack SPEC, the T0 gate record, or Phase 1 through Phase 3 contexts: existing Onyx home chat is the authoring entry point, `send_discount_offer` is the only V2 wedge, explicit approved Slack source identities or source-bundle hashes are required, `source_bundle_hash` is the canonical bundle ID, generated PRs target `parthgupta812/Skills`, `skilllayer/<skill_slug>/<source_bundle_hash>` is the branch namespace, GitHub PR review remains mandatory, `/app/skills` remains read-only, and runtime use remains locked until reviewed/import verification passes.

Phase 5 assumes Phase 4 has provided a narrow `TrustPacketAuthoringTool` path and service-level authoring permission check. If Phase 4 is not present when implementation starts, Phase 5 must stop or implement only the shared lifecycle service behind the same no-side-effect permission boundary. It must not rely on tool routing, persona attachment, `allowed_tool_ids`, or `forced_tool_id` as authorization.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D5-01:** Compose the Phase 4 authoring service with existing trust-packet lifecycle modules. Do not create a parallel authoring system when `TrustPacketGenerationRun`, approved source snapshots, GitHub publisher state, and projection cache can represent the lifecycle.
- **D5-02:** Persist a strict typed authoring payload through `TrustPacketGenerationRun.request_payload`. The payload must reject extra fields and must include enough information to rebuild the run deterministically: `skill_slug`, `source_bundle_hash`, runtime profile `whatsapp`, structure reference, role metadata, safe source snapshot identity, behavior/test identifiers, publish target, and runtime-owner metadata. Do not persist raw chat transcript text as the lifecycle contract.
- **D5-03:** Idempotency for enqueue is keyed by material generation inputs: skill slug, `source_bundle_hash`, artifact/schema version, and deterministic eval/test case IDs. Chat author, timestamps, approver names, technical reviewer, runtime owner, and other role metadata must not create a new branch key or duplicate generation run by themselves.
- **D5-04:** Same skill slug plus same source bundle plus same deterministic test set must return the existing queued/running/succeeded run instead of enqueueing a duplicate worker. A materially changed source identity, approved excerpt, allowed scope, disclosure status, or deterministic test set may create a new run; publish still targets the branch derived from `skill_slug` and `source_bundle_hash`.
- **D5-05:** Chat/tool execution may create or reuse a generation run and enqueue Celery, then return structured status. It must not perform artifact generation, validation, GitHub publication, or projection refresh synchronously inside the chat request.
- **D5-06:** Continue using `enqueue_trust_packet_generation(...)` and the existing `trust_packet_generation_task` path unless implementation proves a second task is necessary. Every enqueue must pass `expires=`, and the worker must use internal deadline, cancellation, lock, retry classification, cleanup, and checkpoint behavior instead of relying on Celery time limits.
- **D5-07:** Generation success means validated artifacts were produced. It is not GitHub publish success, projection freshness, PR review approval, import eligibility, installability, or WhatsApp runtime readiness.
- **D5-08:** GitHub publication may run after validated generation in the same background lifecycle or in a narrow helper invoked by that lifecycle, but publish results must be persisted separately from generation status. Publish failure must not rewrite a successful artifact-generation status into generation failure.
- **D5-09:** The publish target is fixed for V2 generated artifacts: `GitHubRepoTarget(owner="parthgupta812", repo="Skills")`. Runtime/config override of this target is out of scope for V2 except test doubles. Any wrong-repo, moved-repo, or unsafe-URL result must block before writing or projecting a reviewable URL.
- **D5-10:** Existing open draft PRs may be updated only when the branch key matches and exact-head safety passes. If an existing PR is open but no expected head is known, or the expected head differs, treat it as `stale_head` and do not write.
- **D5-11:** Projection identity must include `skill_slug`, `source_bundle_hash`, and generation run identity. Add a persisted `generation_run_id` or equivalent run reference to projection/cache/API output if the current cache cannot link chat, PR, and `/app/skills` status to the same run.
- **D5-12:** Keep the slug-only `/app/skills/{skill_slug}` view as a latest read-only overview, but chat and PR links must include source/run identity, for example `/app/skills/send_discount_offer?source_bundle_hash=<hash>&run_id=<uuid>`. Do not enforce one active bundle per skill just to avoid identity work.
- **D5-13:** `/app/skills` projection should expose lifecycle status even before a full artifact projection exists. If artifacts are missing because the run is queued, generating, missing source, or failed before writing, return a strict lifecycle/status DTO instead of fabricating a `TrustPacketProjection` from nonexistent artifacts.
- **D5-14:** Do not redefine `ReadinessStatus.READY` as runtime readiness. In Phase 5, ready/exact-head states mean reviewable PR/projection only; visible chat and `/app/skills` copy must still show runtime locked until Phase 6 reviewed/import verification passes.
- **D5-15:** Rebuild projection state from persisted run, publish, and cache data rather than from assistant prose. Safe PR URLs, publish state, check status, generation status, freshness, blockers, and runtime lock must be machine-readable.

### Out-of-Scope Temptations
- **D5-16:** Do not add a new authoring-run table unless code inspection proves the existing generation/projection tables cannot represent the lifecycle even with narrow columns or helper models.
- **D5-17:** Do not implement Slack source discovery, broad search, full-channel mining, source ranking, channel joining, or source approval UX. Phase 5 consumes an already-approved `source_bundle_hash` or fails closed.
- **D5-18:** Do not change the Phase 2 artifact contract by branching a second ad hoc renderer for `send_discount_offer`. Use the generalized typed writer path and preserve `refund_eligibility` regression behavior.
- **D5-19:** Do not add product-specific fields to `SendMessageRequest`, `/send-chat-message`, or central chat request models.
- **D5-20:** Do not add a new `/app/skills` authoring, approval, merge, reject, import, publish, or runtime-control UI. Projection is read-only status and review navigation only.
- **D5-21:** Do not implement reviewed/import verification, installable skill import, activation, sandbox push, or WhatsApp-agent execution. Those remain Phase 6 or later.
- **D5-22:** Do not add live GitHub provisioning, GitHub app installation flows, self-service repo setup, or broad repository selection.
- **D5-23:** Do not log raw Slack text, raw customer examples, secrets, unsafe snippets, or prompt-injection content while recording generation, publish, or projection failures.

### File and Module Boundaries
- **D5-24:** Lifecycle orchestration belongs under `backend/onyx/skills/trust_packet/`, preferably as a small authoring/lifecycle service that calls source snapshot, generation, artifact, publisher, and projection helpers. Keep DB queries in `backend/onyx/db/`.
- **D5-25:** Generation state changes belong in `backend/onyx/skills/trust_packet/jobs.py`, `backend/onyx/db/trust_packet_generation.py`, and `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`.
- **D5-26:** The typed authoring payload may live beside the lifecycle service or in a focused trust-packet models module. It must use strict Pydantic models and must not be a loose `dict[str, object]` beyond the DB JSON storage boundary.
- **D5-27:** Artifact invocation belongs through the Phase 2 writer API in `backend/onyx/skills/trust_packet/artifacts.py` and existing validation in `validator.py`. If `send_discount_offer` cannot be rendered by that API, update the writer contract instead of bypassing validation.
- **D5-28:** GitHub publishing changes belong in `backend/onyx/skills/trust_packet/github_publisher.py`, `github_artifacts.py`, and `backend/onyx/db/trust_packet_github.py`. Keep branch-key derivation, safe URL validation, sidecar matching, exact-head checks, and publish lock behavior centralized there.
- **D5-29:** Projection persistence changes belong in `backend/onyx/db/trust_packet_projection.py`, `backend/onyx/skills/trust_packet/projection.py`, and `backend/onyx/server/features/trust_packet/api.py`.
- **D5-30:** If DB schema changes are needed for run identity or publish/projection fields, add them through `backend/onyx/db/models.py` and Alembic revisions under `backend/alembic/versions/`. Do not issue DB queries outside `backend/onyx/db` or `backend/ee/onyx/db`.
- **D5-31:** Frontend projection changes belong in `web/src/lib/trustPacket`, `web/src/sections/skilllayer`, and the existing `/app/skills` route. Do not import new UI from `web/src/components/`.
- **D5-32:** If any LLM extraction or generation is introduced or extended in Phase 5, add an explicit `LLMFlow` value in `backend/onyx/tracing/flows.py` and wrap the call with `llm_generation_span(...)` or `traced_llm_call(...)`. Do not rely on untagged fallback spans.

### Permission and Trust Boundaries
- **D5-33:** Service-level authoring permission must be checked before source snapshot creation, generation-run creation, Celery enqueue, GitHub publish, projection mutation, or runtime-related state write. Basic users and unauthorized forced-tool calls get no side effects.
- **D5-34:** `created_by`, chat author, and role metadata are audit/review fields, not authorization proof. Authorization comes from Onyx permissions at the service boundary.
- **D5-35:** Source approver, business approver, technical reviewer, runtime owner, and GitHub reviewer remain distinct roles. Phase 5 may carry and display these roles, but it must not infer one role from another.
- **D5-36:** A persisted `source_bundle_hash` proves identity only after the current source snapshot is loaded and checked for revocation, drift, unsafe disclosure, and source conflict. Phase 5 must not publish artifacts from a stale, revoked, or unsafe source snapshot just because the hash exists.
- **D5-37:** GitHub PR creation or exact-head validation is not source approval, business approval, runtime-owner approval, import eligibility, installability, activation, or WhatsApp-agent readiness.
- **D5-38:** `/app/skills` can read projection state for basic users, but it must not expose write paths that approve, reject, merge, enqueue, publish, import, install, activate, or write runtime state.
- **D5-39:** Runtime lock dominates every success state. `PR created`, `PR updated`, `exact-head passed`, `projection fresh`, or `reviewable` must still be represented as runtime locked until Phase 6 server verification records import eligibility.

### Source, Generation, Publish, and Projection Failure Modes
- **D5-40:** Source-side Phase 5 failures are missing `source_bundle_hash`, unsupported slug, source-bundle/slug mismatch, missing source snapshot, revoked source, inaccessible source, source drift, unsafe disclosure, source conflict, wrong channel inherited from Phase 3, missing allowed scope, missing role metadata, and missing runtime owner. These must block before generation enqueue or before publish if detected later.
- **D5-41:** Generation enqueue failures are unauthorized caller, duplicate running run, idempotency race, malformed typed payload, extra unknown fields, missing eval/test identifiers, invalid artifact root, Celery enqueue failure, missing `expires=`, tenant mismatch, and no durable run row. They must return structured queued/blocked/error state without partial PR or projection writes.
- **D5-42:** Generation worker failures are lock contention, stale or expired lock, cancellation requested, internal deadline exceeded, payload/snapshot mismatch, retrieval outside approved snapshot, unsupported runtime profile, unsupported structure reference, LLM output parse failure, missing `LLMFlow`, artifact writer failure, validator failure, unsafe runtime `SKILL.md`, PII/secrets, refund residue, ElevenLabs residue, non-atomic artifact write failure, and missing artifacts. These update generation status and checkpoints; they do not create a GitHub PR.
- **D5-43:** Publish failures are wrong target repo, unsafe PR URL, permission denied, GitHub app uninstalled, Actions disabled, rate limit, publish lock contention, missing expected head, stale expected head, closed PR, merged PR, deleted branch, moved repo, inaccessible PR, check stale, sidecar mismatch, validation failure, branch path mismatch, and PR body disclosure issue. These must persist as publish/projection state, not as generation success.
- **D5-44:** Projection failures are missing projection cache, stale cache, GitHub unavailable, unsafe PR URL, skill/source/run mismatch, slug-only ambiguity, artifact load failure, artifact validation failure, stale exact-head validation, projection upsert race, older refresh overwriting newer state, and runtime-lock copy missing. They must be reviewer-safe and must never expose unsafe source text.
- **D5-45:** Partial success is expected and must be explicit: source accepted but not queued, queued but not running, generated but not published, published but check pending, published but stale head, projection failed after publish, and reviewable PR but runtime locked.

### Exact Verification Expectations
- **D5-46:** Documentation-only verification for this context file is `git diff --check` plus a status review confirming only the Phase 5 context artifact was added by this task.
- **D5-47:** Required focused unit verification for Phase 5 implementation should start with:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_jobs.py backend/tests/unit/onyx/skills/trust_packet/test_generation.py backend/tests/unit/onyx/skills/trust_packet/test_github_publisher.py backend/tests/unit/onyx/skills/trust_packet/test_github_publisher_states.py backend/tests/unit/onyx/skills/trust_packet/test_projection.py backend/tests/unit/onyx/skills/trust_packet/test_draft_lifecycle.py`
- **D5-48:** If artifact writer or validator behavior is touched while wiring `send_discount_offer`, also run:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py backend/tests/unit/onyx/skills/trust_packet/test_validator.py backend/tests/unit/onyx/skills/trust_packet/test_schema.py`
- **D5-49:** Required DB verification for generation, publish locks, and projection cache is:
  - `python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/db/test_trust_packet_generation.py backend/tests/external_dependency_unit/db/test_trust_packet_projection.py backend/tests/external_dependency_unit/db/test_trust_packet_github.py`
- **D5-50:** If API or frontend projection identity changes, add/update focused frontend tests for `web/src/lib/trustPacket` and `web/src/sections/skilllayer`, then run the impacted Jest tests from `web/`. If `/app/skills/send_discount_offer` rendering or mobile overflow changes, defer broad Playwright coverage to Phase 6 unless Phase 5 itself modifies visible layout enough to need it.
- **D5-51:** Add or update integration tests through the frontend API boundary for authorized enqueue, unauthorized no-side-effect behavior, queued/generating status, validation failed, publish blocked, PR created/updated, permission denied, stale head, projection failed, and runtime locked. Mock GitHub; do not require live GitHub writes.
- **D5-52:** If Celery task code changes, remember the repo rule: live manual testing requires asking the user to restart the relevant Celery worker because code changes do not auto-restart workers.
- **D5-53:** Live/manual API checks must go through the frontend proxy at `http://localhost:3000/api/...`, not direct backend `:8080` routes.

### Agent Discretion
- **D5-54:** Downstream agents may choose exact helper names, but the concepts must stay recognizable as typed authoring payload, lifecycle orchestration, idempotent generation enqueue, publish result persistence, run/source-aware projection, and runtime-locked read-only status.
- **D5-55:** Downstream agents may add narrow columns to existing generation/projection tables when necessary for run identity or publish state. They must not add a broad new authoring store without updating this context first.
- **D5-56:** If implementation proves an existing helper cannot support the Phase 5 contract, extend the helper in place with tests rather than duplicating similar logic in a second module.
- **D5-57:** If a real implementation conflict appears between this context and the T0 gate record, the T0 gate record wins. Update this context before coding further.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing Phase 5.**

### GStack Source Artifacts
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 design, lifecycle sequence, publish/projection risks, runtime lock, and implementation gates.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - paper-trial source blocker, deterministic branch key, required source snapshot before generation, and PR review expectations.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - critical path and required publish/projection tests.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-092548.md` - earlier checks for projection visibility, draft PR create/update, stale-head handling, and failure modes.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - ENG-T5 is the direct Phase 5 task; ENG-T7 constrains duplicate PR/hash behavior and ENG-T8 constrains LLM tracing.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - DX-T2, DX-T4, and DX-T6 constrain result contracts, status identity, and lifecycle timestamps.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - DESIGN-T1, DESIGN-T3, and DESIGN-T5 constrain chat/projection states and runtime-lock language.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - CEO-T2 and CEO-T4 preserve role separation and pilot metric boundaries.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level decisions and constraints.
- `.planning/REQUIREMENTS.md` - CTP-FLOW-01 through CTP-FLOW-08 are the Phase 5 requirement set.
- `.planning/ROADMAP.md` - Phase 5 goal, inputs, deliverables, acceptance criteria, tests, and dependencies.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 gate answers for source, role, repo, branch, disclosure, duplicate PR, and runtime lock.
- `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md` - prior T0 context that must not be contradicted.
- `.planning/phases/02-generalized-draft-artifact-spec-and-writer/02-CONTEXT.md` - artifact writer and runtime profile context.
- `.planning/phases/03-explicit-slack-source-bundle-intake/03-CONTEXT.md` - source-bundle identity, hash, disclosure, and source failure context.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `web/AGENTS.md` - frontend standards for any `/app/skills` projection work.
- `.planning/codebase/CONVENTIONS.md` - backend typing, import, DB, error, Celery, tracing, and frontend conventions.
- `.planning/codebase/TESTING.md` - pytest, external dependency, integration, Jest, and Playwright command patterns.
- `CONTRIBUTING.md` - engineering best practices, strict typing, boundaries, and small-PR guidance.

### Existing Trust-Packet Code
- `backend/onyx/skills/trust_packet/jobs.py` - generation statuses, idempotency key, locks, deadlines, cancellation, checkpoints, and continuation checks.
- `backend/onyx/db/trust_packet_generation.py` - durable generation run creation, claiming, cancellation, checkpoints, and terminal state helpers.
- `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` - existing `@shared_task`, enqueue with `expires=`, payload validation, artifact writing, and deadline handling.
- `backend/onyx/skills/trust_packet/artifacts.py` - Phase 2 writer API and atomic artifact output.
- `backend/onyx/skills/trust_packet/validator.py` - folder validation before publish/projection.
- `backend/onyx/skills/trust_packet/github_publisher.py` - branch key, safe PR URL, exact-head update, publish states, sidecar validation, and failure classification.
- `backend/onyx/skills/trust_packet/github_artifacts.py` - PR body and exact-head workflow rendering.
- `backend/onyx/db/trust_packet_github.py` - advisory publish lock helper.
- `backend/onyx/skills/trust_packet/projection.py` - reviewer-safe projection DTOs, readiness precedence, exact-head/freshness logic, and safe PR state.
- `backend/onyx/db/trust_packet_projection.py` - projection cache persistence, latest lookup, freshness write rules, and publish-result conversion.
- `backend/onyx/server/features/trust_packet/api.py` - current read-only projection APIs and reviewed/import recording endpoints.
- `web/src/lib/trustPacket` and `web/src/sections/skilllayer` - current frontend projection types, status copy, index/detail pages, and tests.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `derive_generation_idempotency_key(...)` already provides deterministic idempotency over skill slug, `source_bundle_hash`, sorted eval case IDs, and artifact version.
- `create_generation_run(...)` already returns an existing row on idempotency match and records the `run_created` checkpoint.
- `claim_generation_run(...)`, `ensure_generation_can_continue(...)`, and terminal mark helpers already provide worker locks, owner tokens, internal deadlines, cancellation, retry classification, and terminal-state protection.
- `enqueue_trust_packet_generation(...)` already sends the task with `expires=TRUST_PACKET_GENERATION_EXPIRES_SECONDS`.
- `publish_trust_packet(...)` already validates artifacts, sidecars, target-safe PR URLs, deterministic branch keys, publish locks, exact-head updates, closed/merged PRs, Actions-disabled state, rate limits, moved repos, deleted branches, and inaccessible PRs.
- `upsert_projection_cache_from_publish_result(...)` already stores publish state separately from generation status and refuses older refresh writes over newer cache rows.
- `build_trust_packet_projection(...)` already separates generation status, publish state, check status, safe PR URL, exact-head validation, freshness, and readiness blockers.

### Existing Gaps Phase 5 Must Close
- Existing generation payloads are still shaped around the old draft artifact inputs and must be upgraded to the strict Phase 2/4 `send_discount_offer` authoring payload.
- Existing generation worker stops at artifact generation; Phase 5 must wire publish and projection without conflating publish failure with generation failure.
- Existing projection cache does not appear to persist generation run identity. Phase 5 must add run/source identity so chat, PR, and `/app/skills` links cannot drift to the wrong draft.
- Existing `/trust-packet/skills/{skill_slug}` API returns latest-by-slug only. Phase 5 must support source/run-specific lookup for links generated by chat or PR state.
- Existing full projection requires artifacts. Phase 5 needs a strict lifecycle status response for queued/generating/missing-source/pre-artifact failures instead of forcing nonexistent artifacts through `TrustPacketProjection`.
- Existing `ReadinessStatus.READY` means trust packet ready for review, not WhatsApp runtime-ready. Phase 5 visible copy must make runtime lock dominant.

### Established Patterns
- Backend domain models should be strict Pydantic models with `extra="forbid"` and precise string enums.
- DB helper modules own database access; service modules should not issue SQL directly.
- Backend API-visible errors use `OnyxError` or trust-packet error catalog helpers, not `HTTPException` or raw status constants.
- Celery tasks use `@shared_task`, live under `backend/onyx/background/celery/tasks/`, and every enqueue includes `expires=`.
- New FastAPI routes should type return values directly and not add `response_model`.
- Tests should mock GitHub and LLM/provider calls. Live GitHub writes are not required for Phase 5 verification.

### Integration Points
- Phase 4 authoring service calls Phase 5 lifecycle only after service-level permission passes.
- Phase 3 source intake provides the persisted `source_bundle_hash` and safe/redacted source data consumed by Phase 5.
- Phase 2 writer renders and validates `send_discount_offer` artifacts used by Phase 5 publish.
- Phase 5 projection feeds `/app/skills/send_discount_offer` read-only state and future Phase 6 reviewed/import verification.
- Phase 6 must server-verify PR review state, approved source evidence, PR head, exact-head check, blockers, and runtime owner before import/runtime use.

</code_context>

<specifics>
## Specific Phase 5 Locks

- Canonical generated-artifact target is `parthgupta812/Skills`.
- Canonical branch key remains `skilllayer/send_discount_offer/<source_bundle_hash_without_prefix>`.
- Canonical chat/tool response states are `missing_info`, `permission_denied`, `source_rejected`, `queued`, `generating`, `validation_failed`, `publish_blocked`, `stale_head`, `pr_ready`, `projection_failed`, and `runtime_locked`.
- Canonical projection URL for chat/PR status includes at least `source_bundle_hash` and should include `run_id` when persisted.
- Canonical publish success states are `created` and `updated`; every other publisher state blocks review readiness or marks stale/permission-denied as appropriate.
- Canonical runtime copy: the draft PR and `/app/skills` projection are review evidence only; WhatsApp import/use is blocked until reviewed/import verification passes.
- Canonical same-bundle behavior: update the existing open draft PR only with exact-head safety; closed, merged, stale, inaccessible, unsafe, wrong-repo, permission-denied, and rate-limited states block with reviewer-safe status.

</specifics>

<deferred>
## Deferred Ideas

- Runtime import eligibility, installable skill import, activation, sandbox push, and WhatsApp-agent use are Phase 6 or later.
- Broad Slack search, workflow mining, automatic skill discovery, source ranking, multi-skill catalog, fake future skill cards, and new authoring UI remain out of V2.
- Friendly source-bundle aliases remain deferred; implementation identity remains `source_bundle_hash`.
- GitHub app provisioning, self-service repo setup, live GitHub write tests, and customer-owned hosted setup remain outside Phase 5.
- Playwright coverage for full `/app/skills/send_discount_offer` runtime-lock display is expected in Phase 6 unless Phase 5 substantially changes visible layout.

</deferred>

---

*Phase: 5-Typed State, Generation Enqueue, Publish, and Projection Wiring*
*Context gathered: 2026-05-22*
