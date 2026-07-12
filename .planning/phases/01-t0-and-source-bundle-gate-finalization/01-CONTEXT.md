# Phase 1: T0 and Source-Bundle Gate Finalization - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 1 planning; V2 implementation remains blocked until this gate is verified

<domain>
## Phase Boundary

Phase 1 is a planning and gate-finalization phase for `send_discount_offer` chat-to-PR authoring. It turns the approved GStack premise into concrete, code-enforceable gate inputs before any implementation side effects exist.

This phase may update planning and gate records only. It must not implement backend APIs, DB schema, Celery tasks, chat tools, Slack intake, GitHub publishing, projection UI, import, activation, sandbox push, or WhatsApp runtime behavior.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D-01:** Treat `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` as the current T0 source of truth. Do not re-ask decisions already locked there: home chat is the entry point, `send_discount_offer` is the only V2 wedge, explicit Slack `#marketing` message IDs/permalinks or approved bundle IDs are required, GitHub PR review stays mandatory, `/app/skills` stays read-only, and runtime use stays locked.
- **D-02:** Phase 1 success means the gate contract is current and internally consistent across `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, and the T0 gate file. It does not mean the implementation is build-ready.
- **D-03:** Missing T0 fields must be modeled as a blocked or missing-info state before side effects. Missing source links, role metadata, runtime owner, target repo, branch policy, duplicate-PR policy, customer/test examples, or runtime details must not create a source snapshot, generation run, branch, PR, installable skill, runtime artifact, or projection mutation.

### Out-of-Scope Temptations
- **D-04:** Do not broaden Phase 1 into source discovery. Full `#marketing` history, Slack search terms, broad channel scans, unbounded time ranges, and free-form campaign descriptions remain invalid source bundles.
- **D-05:** Do not add a new `/app/skills` authoring or approval UI. `/app/skills` may later project safe status only; GitHub remains the review boundary.
- **D-06:** Do not add product-specific fields to `SendMessageRequest` or `/send-chat-message`. Later implementation must attach authoring through a narrow tool/service path.
- **D-07:** Do not convert the WhatsApp runtime profile into import, install, activation, sandbox push, WhatsApp-agent execution, or runtime readiness. Runtime documents are review evidence until reviewed/import verification passes.

### File and Module Boundaries
- **D-08:** Phase 1 edits belong in planning artifacts under `.planning/` and this context file. Implementation files are out of scope for Phase 1.
- **D-09:** Later source-bundle implementation belongs around `backend/onyx/skills/trust_packet/source_snapshot.py` and `backend/onyx/db/trust_packet_source_snapshot.py`. Do not put DB operations outside `backend/onyx/db` or `backend/ee/onyx/db`.
- **D-10:** Later artifact generalization belongs around `backend/onyx/skills/trust_packet/artifacts.py`, `schema.py`, `validator.py`, and fixture tests. `refund_eligibility` must remain a regression case; `send_discount_offer` must not inherit refund or ElevenLabs residue.
- **D-11:** Later generation state belongs around `backend/onyx/skills/trust_packet/jobs.py`, `generation.py`, `backend/onyx/db/trust_packet_generation.py`, and Celery tasks under `backend/onyx/background/celery/tasks/`. Every enqueue must use `expires=`.
- **D-12:** Later publishing belongs around `backend/onyx/skills/trust_packet/github_publisher.py`, `github_artifacts.py`, and `backend/onyx/db/trust_packet_github.py`. Target generated artifacts only at `parthgupta812/Skills`.
- **D-13:** Later projection belongs around `backend/onyx/skills/trust_packet/projection.py`, `backend/onyx/db/trust_packet_projection.py`, `backend/onyx/server/features/trust_packet/api.py`, `web/src/lib/trustPacket`, and `web/src/sections/skilllayer`.
- **D-14:** Later chat entry belongs in a narrow built-in `TrustPacketAuthoringTool` path under `backend/onyx/tools/` plus a trust-packet service. The service, not tool routing, owns authorization and side-effect checks.

### Permission and Trust Boundaries
- **D-15:** The initial V2 authorization boundary is admin or curator, with a future dedicated skill-authoring permission allowed only if implemented explicitly in the permission enum, persistence, and tests. Basic users must produce no source snapshot, generation run, branch, PR, projection row, installable skill, or runtime artifact even if they force the tool ID.
- **D-16:** `allowed_tool_ids`, `forced_tool_id`, persona tool attachment, and tool availability are routing controls only. They are never authorization evidence.
- **D-17:** Source approver, business approver, technical reviewer, runtime owner, and chat author are distinct roles. A GitHub reviewer may satisfy technical review only when explicitly recorded as that role; GitHub review never implies source approval, business approval, or runtime ownership.
- **D-18:** Runtime lock dominates every other state. `PR created`, `validation passed`, or `projection ready for review` must not imply import eligibility or WhatsApp-agent availability.

### Source Identity and Hashing
- **D-19:** Canonical Slack source records must carry stable identity: workspace/team identity when available, channel ID plus human channel name, message timestamp or message ID, optional thread timestamp, permalink, author metadata only when allowed, message edit/version data when available, approved excerpt, content hash, approver, approval timestamp, allowed scope/data points, and disclosure status.
- **D-20:** Channel name `#marketing` is a human label; code should validate stable Slack channel identity where available and reject wrong-channel or ambiguous-channel inputs.
- **D-21:** An approved bundle ID is valid only if it resolves to the same bounded source-record shape as explicit Slack messages. It is not a shortcut for full-channel history or search.
- **D-22:** The branch-key `source_bundle_hash` should be a stable source-content hash over skill slug, Slack source identities, approved excerpt hashes, allowed scope/data points, and disclosure statuses. It must not include mutable role metadata such as approver name, approval timestamp, technical reviewer, or runtime owner.
- **D-23:** Approval metadata must still be persisted and rendered for review. Metadata-only reapproval can update the same open draft PR only with exact-head safety; material source identity, excerpt, scope, or disclosure changes produce a different source-content hash and therefore a different branch key. Metadata-only reapproval does not change `source_bundle_hash` because mutable role metadata is excluded, so metadata-only updates target the same PR under exact-head safety.

### Source, Generation, Publish, and Projection Failure Modes
- **D-24:** Source intake must fail closed for missing source, full-channel source, wrong channel, inaccessible/private channel, deleted or revoked message, ambiguous thread, source edit/drift, duplicate source identity, unapproved customer example, unsafe disclosure, prompt-injection text, oversized snippet, source conflict, missing approver, or missing allowed scope.
- **D-25:** Generation must fail closed for unsupported slug, missing runtime profile, missing role metadata, missing tests, missing required customer fields, extra unknown payload fields, LLM output parse failure, missing explicit `LLMFlow` instrumentation, generation already running, cancellation, internal deadline exceeded, retrieval outside snapshot, invalid artifacts, runtime `SKILL.md` citations, PII/secrets, refund residue, or ElevenLabs residue.
- **D-26:** GitHub publish must fail closed for wrong target repo, unsafe PR URL, permission denied, app uninstalled, Actions disabled, rate limit, publish lock contention, missing expected head, stale head, closed PR, merged PR, deleted branch, moved repo, inaccessible PR, stale exact-head check, or validation failure.
- **D-27:** Projection must model generation, publish, and GitHub check state separately. Generation success is not publish success; publish success is not exact-head validation; exact-head validation is not runtime import eligibility.
- **D-28:** Projection identity must include `skill_slug`, `source_bundle_hash`, and generation run identity when linking from chat or PR results. Slug-only lookups are acceptable for a latest read-only overview, but side effects and reviewer decisions must not rely on slug alone when multiple source bundles exist.

### Exact Verification Expectations
- **D-29:** Phase 1 verification is documentation verification only: read the GStack source artifacts, `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, the T0 gate record, and repo instructions; confirm this context does not contradict them.
- **D-30:** Phase 1 should run no backend, frontend, Celery, Playwright, or DB tests unless implementation files are touched. The expected checks are `git diff --check` and a targeted status review proving only planning artifacts were added or changed.
- **D-31:** Downstream implementation phases must prove no-side-effect behavior with tests before side effects are introduced: source intake unit tests, strict Pydantic model tests, forced-tool permission tests, artifact golden tests, GitHub publish state tests, projection state tests, import-gate integration tests, and Playwright projection coverage as assigned by `.planning/ROADMAP.md`.

### Agent Discretion
No discretionary implementation choices are granted by Phase 1. If downstream agents find a real code constraint that conflicts with D-19 through D-28, they must update the gate/context before coding rather than silently choosing a different contract.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### GStack Source Artifacts
How to obtain artifacts: these absolute `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/...` paths are machine-local GStack exports; the listed entries below are the exact filenames under that directory. Commit or otherwise source-stabilize copies before any CI-dependent use.

- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 design premise and explicit non-goals.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - paper-trial source blocker, decision rules, required customer fields, edge cases, tests, and rejection reasons.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - required test surfaces and critical path.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-092548.md` - earlier engineering verification notes for tool invocation, stale-head handling, and missing source behavior.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - engineering tasks ENG-T1 through ENG-T8, including Slack identity, authoring permission, lifecycle, duplicate PR policy, and LLM tracing.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - developer-experience tasks for result contract, source examples, status identity, and permission docs.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - design tasks for chat response states, source approval UX, projection states, and runtime lock copy.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - role separation, governed policy compilation framing, and pilot-gate metric concerns.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level decisions and constraints.
- `.planning/REQUIREMENTS.md` - V2 requirements and phase traceability.
- `.planning/ROADMAP.md` - six-phase execution boundary and Phase 1 acceptance criteria.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 gate answers for V2.
- `.planning/pilot-gates/source-eval-runtime-record.md` - prior target repo/runtime ownership evidence; use as background only, not as V2 Slack source approval.
- `.planning/pilot-gates/phase-1-build-readiness.md` and `.planning/pilot-gates/pilot-package-boundary.md` - older Swish/refund gate records; historical background only for the V2 lane.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `web/AGENTS.md` - frontend standards for any later `/app/skills` projection work.
- `CONTRIBUTING.md` - engineering best practices, strict typing, boundaries, and PR size guidance.

### Existing Trust-Packet Code
- `backend/onyx/skills/trust_packet/source_snapshot.py` - current generic source snapshot contract and hash behavior.
- `backend/onyx/db/trust_packet_source_snapshot.py` - persistence boundary for source snapshots.
- `backend/onyx/skills/trust_packet/artifacts.py` - current refund/ElevenLabs-specific artifact writer to generalize later.
- `backend/onyx/skills/trust_packet/schema.py` - canonical `trust_packet.v1` schema.
- `backend/onyx/skills/trust_packet/disclosure.py` - existing disclosure checks for secrets, PII-like values, oversized snippets, and prompt injection.
- `backend/onyx/skills/trust_packet/errors.py` - reviewer-safe error catalog.
- `backend/onyx/skills/trust_packet/jobs.py` and `backend/onyx/db/trust_packet_generation.py` - durable generation state and idempotency helpers.
- `backend/onyx/skills/trust_packet/github_publisher.py` and `backend/onyx/skills/trust_packet/github_artifacts.py` - branch key, exact-head publish, PR rendering, and publish failure state behavior.
- `backend/onyx/skills/trust_packet/projection.py`, `backend/onyx/db/trust_packet_projection.py`, and `backend/onyx/server/features/trust_packet/api.py` - read-only projection, cache, and API behavior.
- `backend/onyx/server/query_and_chat/models.py` - `SendMessageRequest` compatibility-sensitive surface that must not receive product-specific authoring fields.
- `backend/onyx/tools/interface.py`, `backend/onyx/tools/built_in_tools.py`, `backend/onyx/tools/tool_constructor.py`, and `backend/onyx/tools/tool_runner.py` - existing tool architecture and routing controls.
- `backend/onyx/auth/permissions.py` and `backend/onyx/db/enums.py` - current permission model; no dedicated skill-authoring permission exists yet.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ApprovedSourceSnapshot` already provides immutable snapshot validation, duplicate identity checks, hash computation, and drift comparison; it needs Slack-specific identity fields or a Slack-specific wrapper before it can prove message/channel/thread identity.
- `TrustPacketGenerationRun.request_payload` can carry a typed authoring payload if later phases keep strict `extra="forbid"` models and validate before use.
- `derive_publish_branch_key()` already produces `skilllayer/<skill_slug>/<source_bundle_hash>` and `publish_trust_packet()` already guards validation, safe PR URLs, exact-head updates, and closed/merged PR states.
- `TrustPacketProjectionInput` and `build_trust_packet_projection()` already separate generation status, publish state, check status, safe PR URL, freshness, and readiness blockers.
- Existing `OnyxError` and trust-packet error catalog patterns should be extended rather than adding ad hoc `HTTPException` or raw status codes.

### Established Patterns
- Backend API calls from browser/manual tests go through the frontend proxy path at `http://localhost:3000/api/...`.
- New FastAPI routes should type returns directly and avoid `response_model`.
- New Celery tasks use `@shared_task`, live under `backend/onyx/background/celery/tasks/`, and every enqueue includes `expires=`.
- Every LLM, extraction, generation, eval, or intent-classification call gets an explicit `LLMFlow` value; untagged fallback spans are a bug.
- Frontend projection work uses `web/src/lib/trustPacket` and `web/src/sections/skilllayer`; avoid legacy `web/src/components`.

### Integration Points
- Chat entry: built-in tool plus service-level authoring service, not central chat request model changes.
- Source: Slack message/bundle intake resolves to approved snapshot records before generation.
- Generation: typed payload creates or reuses durable generation run with idempotency and checkpoints.
- Publish: validated artifacts target `parthgupta812/Skills` with deterministic branch key and exact-head update.
- Projection: cache and API expose safe read-only status; no approval, publish, import, or runtime write from `/app/skills`.
- Runtime: reviewed/import gate verifies server-side PR/source/head/check/blocker/runtime-owner evidence before any installable or WhatsApp runtime use.

</code_context>

<specifics>
## Specific Ideas

- Canonical first prompt is the T0 prompt in `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`, not the broader paper-trial wording that asked to use the full channel.
- `send_discount_offer` outputs `eligible`, `ineligible`, or `needs_escalation`.
- Required customer/runtime fields include customer/account ID, market/region, segment/cohort tags, WhatsApp consent/outreach eligibility, active/redeemed discount state, checkout/account status, product/category/cart context when campaign-specific, and last offer sent timestamp when duplicate sends matter.
- Minimum deterministic tests cover eligible, ineligible, needs-escalation/missing-info, duplicate-send prevention, expired-offer handling, source conflict, include/exclude conflict, and category exclusion.
- Review artifacts must show decision rules, exclusions, required fields, approved source messages or redacted summaries, deterministic tests, blockers, runtime lock, and next reviewer action.

</specifics>

<deferred>
## Deferred Ideas

- Broad Slack search, workflow mining, automatic skill discovery, multi-skill catalog, and fake future skill cards remain beyond V2.
- New `/app/skills` authoring UI or pre-PR reviewer board remains rejected for V2.
- Hosted/customer-owned Onyx setup remains post-pilot.
- Dedicated skill-authoring permission can be added in a later implementation phase only with explicit enum, persistence, UI/docs, and tests.
- Runtime import, install, activation, sandbox push, and WhatsApp-agent execution are Phase 6 or later after reviewed/import verification.

</deferred>

---

*Phase: 1-T0 and Source-Bundle Gate Finalization*
*Context gathered: 2026-05-22*
