# Phase 2: Generalized Draft Artifact Spec and Writer - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 2 planning after Phase 1/T0 gates remain treated as authoritative preconditions

<domain>
## Phase Boundary

Phase 2 generalizes local draft artifact writing for trust-packet Skill Folders. The phase is about typed writer inputs, deterministic file rendering, local validation, and regression coverage for `refund_eligibility` while adding `send_discount_offer` WhatsApp output.

Phase 2 must not reopen decisions already locked by the May 22 GStack SPEC, `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`, or `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md`: existing Onyx home chat is the authoring entry point, explicit approved Slack `#marketing` message IDs/permalinks or approved bundle IDs are required, `parthgupta812/Skills` is the generated-artifact repo, `skilllayer/<skill_slug>/<source_bundle_hash>` is the branch namespace, GitHub PR review remains mandatory, `/app/skills` remains read-only, and runtime use remains locked until reviewed/import verification passes.

Phase 2 may use typed fixture/spec inputs that represent approved source snapshots. It must not require live Slack intake, live chat invocation, Celery generation, GitHub publishing, projection writes, runtime import, sandbox push, or WhatsApp-agent execution.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D2-01:** Add a typed draft artifact spec surface for generated trust-packet folders. The spec must be strict, typed, and `extra="forbid"` so unknown fields fail during model validation rather than being ignored.
- **D2-02:** The spec should capture only what the writer needs: skill slug, structure reference, approved source snapshot, runtime profiles, behavior/decision rules, required runtime/customer fields, edge cases, deterministic tests, blockers, and review copy. Do not add a generic workflow-authoring DSL.
- **D2-03:** `send_discount_offer` output must be rendered from the typed spec, not by post-processing or string-replacing the `refund_eligibility` output.
- **D2-04:** `refund_eligibility` must remain a first-class regression path. Existing fixtures and current writer behavior should still validate after the writer is generalized.
- **D2-05:** `trust_packet.v1` remains the schema for Phase 2. Skill-specific behavior fields belong in the typed writer spec, rendered `SKILL.md`, `edge_cases.md`, generated tests, runtime profile docs, and `REVIEW.md`; do not create a schema v2 unless implementation proves v1 cannot represent the contract.
- **D2-06:** `structure_reference_slug="refund_eligibility"` is review metadata and renderer guidance. It does not permit refund-specific text, test names, runtime docs, or ElevenLabs instructions to leak into `send_discount_offer`.
- **D2-07:** The WhatsApp runtime profile is a review artifact only. It must document input facts, output statuses, and that checkout applies discounts separately; it must not claim install, activation, runtime readiness, sandbox push, or WhatsApp-agent availability.
- **D2-08:** Generated `send_discount_offer` tests must be deterministic local tests under `tests/` and cover at least eligible, ineligible, and `needs_escalation` outcomes. They should include the paper-trial cases for duplicate sends, expired campaigns, missing fields, source conflicts, include/exclude conflicts, and category exclusions when supplied in the spec.
- **D2-09:** Sidecar files must keep the existing publisher contract: `approved_sources.json` mirrors `trust_packet.json.approved_sources`, and `sources.json` mirrors the evidence summary expected by current GitHub publishing validation.
- **D2-10:** Phase 2 may introduce a checked-in golden `send_discount_offer` fixture if that is the simplest way to prove output shape. It must not add fake catalog data, future skill cards, or runtime-ready examples.

### Out-of-Scope Temptations
- **D2-11:** Do not connect this writer to home chat, `TrustPacketAuthoringTool`, `/send-chat-message`, `SendMessageRequest`, tool routing, personas, or authoring permissions. Those are Phase 4.
- **D2-12:** Do not implement Slack permalink parsing, Slack API lookup, channel validation, approved bundle persistence, source reapproval behavior, or wrong-channel checks. Those are Phase 3. Phase 2 only consumes already-bounded `ApprovedSourceSnapshot`-like inputs.
- **D2-13:** Do not enqueue Celery jobs, create generation runs, add durable authoring state, publish GitHub PRs, update projection rows, or add `/app/skills` UI states. Those are Phase 5.
- **D2-14:** Do not implement reviewed/import eligibility, installable skill records, runtime import, activation, sandbox push, WhatsApp-agent wiring, or runtime execution. Those are Phase 6 or later.
- **D2-15:** Do not add DB queries or migrations for Phase 2. The writer remains filesystem/local-model logic.
- **D2-16:** Do not broaden V2 into a multi-skill catalog. The writer may be generic enough for more skills, but Phase 2 proof is `refund_eligibility` plus `send_discount_offer`.

### File and Module Boundaries
- **D2-17:** Primary Phase 2 implementation belongs in `backend/onyx/skills/trust_packet/artifacts.py`. Keep the public writer API discoverable from the current module.
- **D2-18:** If the spec models make `artifacts.py` too bulky, the only acceptable split for this phase is a small sibling module under `backend/onyx/skills/trust_packet/`, such as `artifact_specs.py`, re-exported from `backend/onyx/skills/trust_packet/__init__.py`.
- **D2-19:** Validation additions belong in `backend/onyx/skills/trust_packet/validator.py`, disclosure checks in `backend/onyx/skills/trust_packet/disclosure.py`, and reviewer-safe error additions in `backend/onyx/skills/trust_packet/errors.py`.
- **D2-20:** Existing schema changes, if any, belong only in `backend/onyx/skills/trust_packet/schema.py` and must preserve `trust_packet.v1` compatibility for current fixtures.
- **D2-21:** Tests belong under `backend/tests/unit/onyx/skills/trust_packet/`, with fixture files under `backend/tests/fixtures/trust_packet/` only when a golden fixture is needed.
- **D2-22:** Do not modify `backend/onyx/tools/`, `backend/onyx/server/query_and_chat/`, `backend/onyx/server/features/trust_packet/`, `backend/onyx/db/`, `backend/onyx/background/celery/`, `backend/onyx/skills/trust_packet/github_publisher.py`, `backend/onyx/skills/trust_packet/projection.py`, or `web/` for Phase 2 unless a test-only import needs adjustment. If a real code dependency forces touching those areas, stop and update this context before coding.

### Permission and Trust Boundaries
- **D2-23:** The artifact writer is not an authorization boundary. It must assume the caller already passed Phase 1/3/4 gates, but it must still fail closed on incomplete or unsafe typed inputs.
- **D2-24:** Approved source evidence in Phase 2 means a bounded snapshot object with stable identity and content hash. A string like "use #marketing" or free-form source description is not a valid writer input.
- **D2-25:** Source approver, business approver, technical reviewer, runtime owner, and chat author remain distinct roles. Phase 2 review output may display these roles when provided, but must not infer them from GitHub reviewer, source approver, or runtime profile owner.
- **D2-26:** Runtime `SKILL.md` remains citation-free and agent-agnostic. Slack URLs, raw source evidence, `source_id`, `sources.json`, `approved_sources.json`, retrieval snippets, customer PII, secrets, and review-only provenance belong in review artifacts, not runtime instructions.
- **D2-27:** Validation passing only means local draft artifacts satisfy `trust_packet.v1` and Phase 2 writer rules. It is not publish success, PR approval, import eligibility, or runtime readiness.

### Source, Generation, Publish, and Projection Failure Modes
- **D2-28:** Source-input failure modes for Phase 2 are missing snapshot identity, empty source entries, duplicate source identities, evidence referencing unapproved sources, missing approved evidence for a claim without a blocker, unsafe disclosure text, oversized snippets, prompt-injection text, PII/secrets that cannot be safely redacted, and snapshot hash mismatch.
- **D2-29:** Writer/spec failure modes are unknown spec fields, unsupported or missing runtime profile, unsupported or missing structure reference, invalid skill slug, missing behavior rules, missing required customer/runtime fields, missing deterministic tests, fewer than five tests, missing eligible/ineligible/needs-escalation coverage for `send_discount_offer`, unresolved blockers without review copy, and invalid claim/evidence/test relationships.
- **D2-30:** Artifact-rendering failure modes are missing required files, sidecars not matching `trust_packet.json`, runtime profile path escaping the artifact root, unsafe file names, symlink artifacts, refund residue in `send_discount_offer`, ElevenLabs residue in `send_discount_offer`, WhatsApp residue in `refund_eligibility`, runtime citations, and non-atomic replacement leaving partial output.
- **D2-31:** Generation failure modes that involve LLM parsing, retrieval outside snapshot, cancellation, internal deadline, idempotency, Celery expiry, and progress checkpoints are only documented for later phases unless Phase 2 introduces an LLM call. If any LLM call is added in Phase 2, it must add an explicit `LLMFlow` enum and tests proving no untagged fallback path.
- **D2-32:** Publish failure modes such as wrong repo, unsafe PR URL, permission denied, rate limits, stale exact-head, closed PR, merged PR, deleted branch, or inaccessible PR are out of scope for Phase 2. The Phase 2 verification boundary stops before GitHub publishing.
- **D2-33:** Projection failure modes such as stale status, wrong source-bundle/run identity, slug-only ambiguity, and runtime-lock display are out of scope for Phase 2. The Phase 2 writer may include enough metadata for later projection, but must not write projection state.

### Exact Verification Expectations
- **D2-34:** Required unit verification for Phase 2 planning/implementation should start with:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py`
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_validator.py backend/tests/unit/onyx/skills/trust_packet/test_schema.py`
- **D2-35:** If disclosure, source snapshot, or error catalog behavior changes, also run the focused impacted tests:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_disclosure.py backend/tests/unit/onyx/skills/trust_packet/test_source_snapshot.py backend/tests/unit/onyx/skills/trust_packet/test_status_and_errors.py`
- **D2-36:** If a `send_discount_offer` golden fixture is added, run validation against both golden fixtures and assert `refund_eligibility` still has ElevenLabs runtime output while `send_discount_offer` has WhatsApp runtime output and no refund/ElevenLabs residue.
- **D2-37:** No integration, Playwright, DB, Celery, live Slack, or GitHub tests are expected for Phase 2 unless implementation crosses the boundaries above. If those tests become necessary, that is evidence the phase scope has leaked.
- **D2-38:** Documentation-only context verification for this file is `git diff --check` plus a status review confirming only the new Phase 2 context artifact was added by this task.

### Agent Discretion
- **D2-39:** Downstream agents may choose exact class and helper names, but the public concept must stay recognizable as `DraftSkillArtifactSpec` or an equivalent typed draft artifact spec.
- **D2-40:** Downstream agents may keep `write_draft_trust_packet_artifacts(...)` as a compatibility wrapper for existing callers, or introduce a new spec-based writer function and update callers/tests narrowly. They must preserve current refund behavior.
- **D2-41:** If code inspection shows an existing validator/publisher contract would reject the required `send_discount_offer` shape, update the writer/validator contract in this phase rather than bypassing validation.
- **D2-42:** If a real implementation conflict appears between this context and the T0 gate record, the T0 gate record wins. Update this context before coding further.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing Phase 2.**

### GStack Source Artifacts
How to obtain artifacts: these are machine-local GStack exports. In this environment, downstream agents should retrieve these exact filenames from `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/`: `nirmit-main-design-20260522-134624.md`, `nirmit-main-paper-trial-send-discount-offer-20260522-103327.md`, `nirmit-main-eng-review-test-plan-20260522-110035.md`, `nirmit-main-eng-review-test-plan-20260522-092548.md`, `tasks-eng-review-20260522-110403.jsonl`, `tasks-devex-review-20260522-110727.jsonl`, `tasks-design-review-20260522-162355.jsonl`, and `tasks-ceo-review-20260522-161251.jsonl`. Commit or otherwise source-stabilize copies before any CI-dependent use.

- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 premise, chat-to-PR boundaries, artifact paths, runtime gate, and non-goals.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - `send_discount_offer` decision rules, required customer fields, edge cases, deterministic tests, and PR rejection reasons.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - required test surfaces and critical path.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-092548.md` - earlier engineering notes for missing source, stale-head handling, and artifact residue risks.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - ENG-T2 is the direct Phase 2 task; ENG-T7 and ENG-T8 are relevant boundary reminders.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - DX-T2/DX-T3 identify result/source examples that later phases need from the spec.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - design state and runtime-lock copy concerns to preserve in review output.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - role separation and governed policy compilation framing.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level decisions and constraints.
- `.planning/REQUIREMENTS.md` - CTP-ART-01 through CTP-ART-06 are the Phase 2 requirement set.
- `.planning/ROADMAP.md` - Phase 2 goal, inputs, deliverables, acceptance criteria, tests, and dependencies.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 gate answers for source, role, repo, branch, disclosure, duplicate PR, and runtime lock.
- `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md` - prior context that must not be re-asked or contradicted.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `.planning/codebase/ARCHITECTURE.md` - current Onyx architecture map.
- `.planning/codebase/CONVENTIONS.md` - backend typing, import, error handling, comments, and module conventions.
- `.planning/codebase/TESTING.md` - pytest tiering and focused command patterns.
- `CONTRIBUTING.md` - engineering best practices and review expectations.

### Existing Trust-Packet Code
- `backend/onyx/skills/trust_packet/artifacts.py` - current refund/ElevenLabs-specific writer to generalize.
- `backend/onyx/skills/trust_packet/schema.py` - canonical `trust_packet.v1` schema.
- `backend/onyx/skills/trust_packet/validator.py` - required file, schema, runtime citation, and runtime profile path checks.
- `backend/onyx/skills/trust_packet/disclosure.py` - current secret, PII-like value, oversized snippet, and prompt-injection checks.
- `backend/onyx/skills/trust_packet/errors.py` - reviewer-safe trust-packet error catalog.
- `backend/onyx/skills/trust_packet/source_snapshot.py` - existing approved source snapshot identity/hash model consumed by Phase 2.
- `backend/onyx/skills/trust_packet/github_publisher.py` - sidecar matching contract to preserve even though publishing is out of scope.
- `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` - current writer regression suite.
- `backend/tests/fixtures/trust_packet/refund_eligibility_valid` - current golden fixture and regression shape.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `artifacts.py` already uses Pydantic `extra="forbid"` frozen input models, disclosure checks, atomic staging/replacement, folder validation before replacement, and rollback on failure. Preserve those properties.
- `ApprovedSourceSnapshot` already computes a stable hash and rejects duplicate source IDs and duplicate source identities. Phase 2 should consume this model instead of inventing a separate source container.
- `TrustPacket` already validates approved source, evidence, claim, blocker, test, and runtime profile relationships. Prefer adding writer-level spec validation before constructing the packet rather than weakening schema validation.
- `validate_trust_packet_folder()` already checks required files, `trust_packet.json`, runtime citation markers, minimum test count, impossible ready state, and runtime profile path existence. Extend it only for Phase 2 writer guarantees that cannot be enforced by the spec alone.
- `github_publisher.py` validates sidecars against `trust_packet.json`; Phase 2 output must remain compatible with that later publish path.

### Established Patterns
- Backend models use Pydantic and explicit strict fields. Keep new models typed and avoid loose `dict[str, object]` payloads for writer contracts.
- Raise `OnyxError` through `onyx_error_for(...)` or existing error catalog helpers for trust-packet writer failures; do not introduce `HTTPException`.
- Keep all output rendering deterministic and sorted where the current code expects stable JSON.
- Keep file writes local to the output root, avoid symlinks, and preserve atomic replacement semantics.
- Keep tests focused on isolated unit behavior. Phase 2 should not need live Onyx services.

### Integration Points
- Phase 3 will convert explicit Slack inputs into an approved source snapshot shape before calling the writer.
- Phase 4 will route home-chat authoring intent to services that prepare typed writer inputs; the writer itself should stay unaware of chat/tool authorization.
- Phase 5 will invoke the writer from durable generation jobs and publish the validated folder to GitHub.
- Phase 6 will use runtime profile output as review evidence while enforcing reviewed/import verification before any runtime use.

</code_context>

<specifics>
## Specific Phase 2 Locks

- `send_discount_offer` output statuses are exactly `eligible`, `ineligible`, and `needs_escalation`.
- Required customer/runtime fields are customer/account ID, market or region, segment/cohort tags, WhatsApp consent/outreach eligibility, active or redeemed discount state, checkout/account status, product/category/cart context when campaign-specific, and last offer sent timestamp when duplicate sends matter.
- Minimum `send_discount_offer` deterministic cases cover eligible, ineligible, missing-info escalation, duplicate-send prevention, expired-offer handling, source conflict, include/exclude conflict, and category exclusion when those inputs are supplied.
- `send_discount_offer/SKILL.md` must describe the decision behavior and escalation rule without Slack links, source IDs, raw snippets, customer PII, secrets, or review-only provenance.
- `send_discount_offer/runtimes/whatsapp.md` must state that the WhatsApp agent receives customer facts/list context, the skill returns per-customer decision statuses and reasons/blockers, and checkout applies any discount separately.
- `send_discount_offer/REVIEW.md` must make reviewer action clear: verify approved sources, decision rules, exclusions, required fields, edge cases, tests, blockers, runtime lock, and absence of unsafe disclosure.
- `refund_eligibility` should keep its current review shape and ElevenLabs runtime profile unless changed only to pass the same generalized spec path.

</specifics>

<deferred>
## Deferred Ideas

- Live Slack source intake, Slack identity proof, approved bundle persistence, and wrong-channel failure states are Phase 3.
- Chat tool registration, permission checks, result templates, and forced-tool bypass tests are Phase 4.
- Durable generation state, Celery task enqueue, idempotency, GitHub draft PR create/update, and `/app/skills` projection states are Phase 5.
- Reviewed/import verification, installable skill import, runtime activation, sandbox push, and WhatsApp-agent use are Phase 6 or later.
- Broad Slack search, workflow mining, automatic skill discovery, new `/app/skills` authoring UI, pre-PR reviewer board, multi-skill catalog, and fake future skill cards remain out of V2.

</deferred>

---

*Phase: 2-Generalized Draft Artifact Spec and Writer*
*Context gathered: 2026-05-22*
