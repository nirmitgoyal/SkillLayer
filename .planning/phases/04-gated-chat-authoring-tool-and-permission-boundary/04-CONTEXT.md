# Phase 4: Gated Chat Authoring Tool and Permission Boundary - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 4 planning after Phase 1/T0, Phase 2 writer, and Phase 3 source-intake contexts remain authoritative preconditions

<domain>
## Phase Boundary

Phase 4 connects existing Onyx home chat to the `send_discount_offer` authoring path through a narrow built-in tool and a service-level permission gate. The phase owns tool registration, strict authoring request/result models, permission enforcement before side effects, structured chat-facing status, and no-side-effect denial for unauthorized or invalid requests.

Phase 4 must not reopen decisions already locked by the May 22 GStack SPEC, `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`, or `.planning/phases/01-*`, `02-*`, and `03-*` context files: existing home chat is the entry point, `send_discount_offer` is the only V2 wedge, explicit Slack `#marketing` source identities or `source_bundle_hash` are required, `parthgupta812/Skills` is the generated-artifact repo, `skilllayer/<skill_slug>/<source_bundle_hash>` is the branch namespace, GitHub PR review remains mandatory, `/app/skills` remains read-only, and runtime use remains locked until reviewed/import verification passes.

Phase 4 may call existing or Phase 3 source-intake services only after the authoring permission check in D4-04 passes. For explicit Slack references, the `send_discount_offer` tool may synchronously invoke the Phase 3 intake service to validate or create the approved source snapshot before returning a structured result; for `source_bundle_hash`, Phase 4 only validates or consumes an already-persisted snapshot. Phase 4 does not enqueue generation or create generation runs on its own; D4-08 requires real durable state before returning queued/generating states, and Phase 5 owns asynchronous generation and D5-40 source-side failure handling. It must not implement broad Slack search, artifact rendering, Celery generation, GitHub publishing, projection writes, reviewed/import gates, runtime import, sandbox push, or WhatsApp-agent execution. Those remain Phase 2/3/5/6 responsibilities.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D4-01:** Add a built-in `TrustPacketAuthoringTool` with an LLM-facing tool name such as `trust_packet_authoring`. The class name must stay recognizable as `TrustPacketAuthoringTool` because the GStack SPEC, task files, and tests name that concept.
- **D4-02:** Seed the built-in tool row with an Alembic migration and make it reachable from the existing home-chat/default assistant path using the repo's current built-in tool/persona association pattern. Tool visibility and persona attachment are routing only; they do not authorize authoring.
- **D4-03:** Add a trust-packet authoring service layer that the tool delegates to. The tool should be thin: parse strict tool arguments, pass actor/request data to the service, and return a structured result. Permission, source, and side-effect decisions belong in the service.
- **D4-04:** Enforce authoring permission as the first service action before source snapshot creation, generation-run creation, Celery enqueue, GitHub publish, or projection mutation. Unauthorized users must get a structured `permission_denied` result and no database, GitHub, filesystem, or projection side effects.
- **D4-05:** Use existing admin/curator/global-curator roles as the initial V1 authoring permission boundary. A dedicated skill-authoring permission is out of Phase 4 unless implemented completely in the permission enum, persistence/group APIs, docs, and tests in the same change.
- **D4-06:** Keep the central chat API contract stable. Do not add `send_discount_offer`, trust-packet, Slack-source, runtime, role, or publish fields to `SendMessageRequest`, `/chat/send-chat-message`, or the central chat endpoint request model.
- **D4-07:** Define strict Pydantic models with `extra="forbid"` for the authoring request and result. Unknown fields must produce a structured invalid-request result, not silent ignore and not a partial side effect.
- **D4-08:** The Phase 4 tool may return source or request blockers and may look up already-persisted status. It must not return `queued` unless a real generation run exists, and it must not fake PR or projection state before Phase 5 implements those side effects.
- **D4-09:** Any chat-facing status must be machine-readable first and user-readable second. The LLM-facing response can be short prose, but the service result must carry stable state, issue code, owner, retryability, source/run identity, and safe links where available.
- **D4-10:** If the implementation uses the LLM only through the existing chat tool-call path, no new `LLMFlow` is needed in Phase 4. If it adds any new intent-classification, argument-extraction, generation, eval, or summarization LLM call inside the authoring path, it must add an explicit `LLMFlow` enum and tests proving no fallback to untagged spans.

### Request and Result Contract
- **D4-11:** `TrustPacketAuthoringRequest` must include these typed concepts and reject broad substitutes:
  - `skill_slug`, limited by service validation to `send_discount_offer`.
  - Exactly one bounded source input: either `source_bundle_hash` or Phase 3-approved Slack source references. Supplying both or neither is a validation error; prefer enforcing this with `TrustPacketAuthoringRequest.model_validator` and mapping normal chat behavior through D4-12 to `validation_failed` with `exactly one source input required`. A channel name, search term, or "use #marketing" is invalid.
  - `structure_reference_slug`, expected to be `refund_eligibility` for this wedge.
  - `runtime_profile`, expected to be `whatsapp`.
  - Role metadata for source approver, business approver, technical reviewer, and runtime owner, without inferring one role from another.
  - Customer/runtime field names and deterministic test examples needed by the writer/generation path.
  - `publish_intent`, limited to draft PR review; it must not express install, activation, import, sandbox push, or runtime use.
- **D4-12:** Missing source, missing runtime, missing tests, missing role metadata, unsupported slug, unsafe source text, invalid source input, and extra unknown fields must all be represented as structured results. Do not let Pydantic validation errors surface as generic tool failures in normal chat behavior.
- **D4-13:** Use these canonical result state values for the service model: `missing_info`, `permission_denied`, `source_rejected`, `queued`, `generating`, `validation_failed`, `publish_blocked`, `stale_head`, `pr_ready`, `projection_failed`, and `runtime_locked`. The roadmap wording "PR created" maps to `pr_ready`; it means a safe review PR exists, not runtime readiness.
- **D4-14:** `TrustPacketAuthoringResult` must include at least: `state`, `human_message`, `next_action`, `issue_code`, `retryable`, `owner`, `run_id`, `source_bundle_hash`, `pr_url`, and `projection_url`. `run_id` is `Optional[str]`: pre-enqueue states such as request-level `validation_failed`, `source_rejected`, `missing_info`, and `permission_denied` must set `run_id=None` when no durable run exists. Once a durable run exists, queued, generating, post-run validation/source failures, publish-blocked, stale-head, `pr_ready`, projection-failed, and runtime-locked states require a non-empty durable run ID. Optional fields should be `None`, not empty strings.
- **D4-15:** `pr_url` may be present only after safe GitHub publication. `projection_url` may be present only if it resolves to the same `skill_slug` plus `source_bundle_hash` or run identity. Until source-bundle-aware projection links exist, return `projection_url=None` and include identity fields instead.
- **D4-16:** The tool may serialize the structured result into `ToolResponse.rich_response` as JSON and use a concise `llm_facing_response`. Do not broaden `ToolResponse`, streaming packet unions, or frontend renderers in Phase 4 unless implementation proves JSON rich response cannot support tests.

### Out-of-Scope Temptations
- **D4-17:** Do not add a new `/app/skills` authoring UI, approval UI, pre-PR reviewer board, wizard, or fake future skill cards.
- **D4-18:** Do not let `allowed_tool_ids`, `forced_tool_id`, persona tool attachment, tool visibility, or tool availability stand in for authorization.
- **D4-19:** Do not add broad workflow detection, Slack mining, Slack search, channel-history ingestion, source ranking, or automatic campaign inference.
- **D4-20:** Do not generate artifacts, run validation, publish to GitHub, refresh projection, or poll checks synchronously inside `/chat/send-chat-message`.
- **D4-21:** Do not add a parallel authoring-run table in Phase 4. Typed authoring payloads should be designed to fit existing source snapshot, generation, and projection state that Phase 5 will wire.
- **D4-22:** Do not claim a skill is installed, active, importable, sandbox-pushed, WhatsApp-ready, or runtime-ready. Runtime lock remains dominant even after a draft PR exists.

### File and Module Boundaries
- **D4-23:** Tool implementation belongs under `backend/onyx/tools/tool_implementations/trust_packet_authoring/`, with a thin `TrustPacketAuthoringTool` class following existing `Tool` patterns.
- **D4-24:** Built-in registration belongs in `backend/onyx/tools/built_in_tools.py`; construction belongs in `backend/onyx/tools/tool_constructor.py`; database seeding belongs in a focused Alembic migration under `backend/alembic/versions/`.
- **D4-25:** Authoring request/result models, permission helpers, state mapping, and orchestration belong under `backend/onyx/skills/trust_packet/`, preferably a focused module such as `authoring.py`. Re-export from `backend/onyx/skills/trust_packet/__init__.py` only if existing trust-packet modules already expose comparable public symbols.
- **D4-26:** DB reads/writes must go through helpers in `backend/onyx/db/`. If Phase 4 only checks existing source/generation/projection state, use existing helpers. If a new helper is required, add it under the relevant `backend/onyx/db/trust_packet_*.py` module.
- **D4-27:** Source-intake behavior remains under Phase 3 modules such as `backend/onyx/skills/trust_packet/source_snapshot.py` and the Slack intake module. The Phase 4 tool must consume their typed results; it must not re-parse Slack links with an ad hoc implementation.
- **D4-28:** Generation and enqueue code remains under `backend/onyx/db/trust_packet_generation.py`, `backend/onyx/skills/trust_packet/jobs.py`, and `backend/onyx/background/celery/tasks/trust_packet_generation/`. Phase 4 may define payload shape but must not duplicate generation-run or Celery logic.
- **D4-29:** GitHub publishing remains under `backend/onyx/skills/trust_packet/github_publisher.py`, `github_artifacts.py`, and `backend/onyx/db/trust_packet_github.py`. Phase 4 result mapping may name publish states, but actual publishing is Phase 5.
- **D4-30:** Projection remains under `backend/onyx/skills/trust_packet/projection.py`, `backend/onyx/db/trust_packet_projection.py`, `backend/onyx/server/features/trust_packet/api.py`, `web/src/lib/trustPacket`, and `web/src/sections/skilllayer`. Phase 4 must not mutate projection rows.
- **D4-31:** Tests for models/services belong under `backend/tests/unit/onyx/skills/trust_packet/`; tests for tool construction/execution belong under `backend/tests/unit/onyx/tools/`; end-to-end chat permission tests belong under `backend/tests/integration/tests/llm_workflows/` or `backend/tests/integration/tests/skills/` using the existing `ChatSessionManager`.

### Permission and Trust Boundaries
- **D4-32:** Build a pure permission helper for tool/service use rather than relying on FastAPI dependencies like `current_curator_or_admin_user`. The helper may share role semantics, but it must run inside the service before any side effect.
- **D4-33:** In HTTP contexts, insufficient authoring permission should map to `OnyxErrorCode.INSUFFICIENT_PERMISSIONS`. In chat-tool contexts, the tool should convert that denial into `TrustPacketAuthoringResult(state="permission_denied")` so the chat response remains structured.
- **D4-34:** Service authorization must use authenticated user state, not user-provided role fields in the tool request. Request role metadata is review evidence only and cannot authorize the caller.
- **D4-35:** Authorized authoring does not imply source approval, business approval, technical review, runtime ownership, GitHub approval, import eligibility, or runtime readiness. The result model must keep these concepts separate.
- **D4-36:** `forced_tool_id` tests must prove the important case: the tool is available and forced, but a basic user still creates no source snapshot, generation run, PR, projection row, installable skill, or runtime artifact.
- **D4-37:** Logging must not include raw Slack text, customer examples, secrets, PII, or unsafe snippets. Logs may include skill slug, source hash, run ID, issue code, state, and retryability.

### Source, Generation, Publish, and Projection Failure Modes
- **D4-38:** Source failures map to `missing_info` or `source_rejected` before generation. Missing source, channel-only source, broad `#marketing` request, unsupported bundle hash, wrong channel, private/inaccessible source, deleted/revoked source, ambiguous thread, source drift, unsafe disclosure, source conflict, and unapproved customer examples must create no generation run.
- **D4-39:** Request/model failures map to `missing_info` or `validation_failed` with no side effects. This includes unsupported slug, unsupported structure reference, missing WhatsApp runtime, missing deterministic tests, missing required customer fields, missing role metadata, invalid publish intent, and extra unknown fields.
- **D4-40:** Generation states are read or returned only from real durable state. `queued` requires a persisted generation run in `queued`; `generating` maps from `running` or equivalent in-progress state; `validation_failed` maps from real validation or generation failure. Phase 4 must not represent a synchronous chat request as generation progress.
- **D4-41:** Publish failures are represented but not produced by Phase 4. Permission denied, rate limit, Actions disabled, unsafe PR URL, wrong repo, missing target repo, closed PR, merged PR, stale expected head, deleted branch, app unavailable, and lock contention must map to `publish_blocked` or `stale_head` when Phase 5 supplies publish state.
- **D4-42:** `pr_ready` must require a safe PR URL from the publisher path. It must not mean exact-head check passed, reviewed/import gate passed, or runtime ready unless those later states are separately verified.
- **D4-43:** Projection failures are represented but not produced by Phase 4. Missing cache, stale cache, slug/source mismatch, projection build error, GitHub unavailable, and wrong active draft must map to `projection_failed` or a status with no unsafe link. Slug-only projection links are not acceptable for a specific run when multiple source bundles may exist.
- **D4-44:** `runtime_locked` is the dominant success-adjacent state whenever a draft PR/projection exists but reviewed/import evidence is missing. Chat copy must explicitly say the skill is reviewable but not importable or usable by WhatsApp.
- **D4-45:** If a status cannot be classified safely, return `validation_failed` or `projection_failed` with a reviewer-safe issue code and no side effects rather than optimistic prose.

### Exact Verification Expectations
- **D4-46:** Documentation-only verification for this context file is `git diff --check` plus a status review confirming this task added only the Phase 4 context artifact.
- **D4-47:** Required Phase 4 unit verification for implementation should start with:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_authoring.py`
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/tools/test_trust_packet_authoring_tool.py backend/tests/unit/onyx/tools/test_tool_runner.py`
- **D4-48:** If built-in tool seeding or default assistant attachment changes, also run:
  - `python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration/tests/migrations/test_tool_seeding.py`
  - a focused migration check for the new Alembic revision.
- **D4-49:** Required integration verification for the chat boundary is a frontend API-boundary test through `/chat/send-chat-message` using `ChatSessionManager` and mock LLM tool calls:
  - Authorized admin/curator with bounded source input reaches the authoring service and returns a structured result.
  - Basic user with the same persona/tool and forced tool ID returns `permission_denied`.
  - The unauthorized path leaves no source snapshot, generation run, GitHub publish row, projection row, installable skill, or runtime artifact.
- **D4-50:** If Phase 4 adds a dedicated permission token instead of role-only authorization, also run focused permission propagation tests under `backend/tests/integration/tests/permissions/` and prove the token is stored, implied, toggled, and denied correctly.
- **D4-51:** No Playwright, live Slack, live GitHub, Celery worker, artifact golden, projection UI, or reviewed/import tests are expected for Phase 4 unless implementation crosses the boundaries above. If those tests become necessary, the plan has leaked into Phase 5 or Phase 6 and this context must be updated.

### Agent Discretion
- **D4-52:** Downstream agents may choose exact helper names, but the public concepts must stay recognizable as `TrustPacketAuthoringTool`, `TrustPacketAuthoringRequest`, `TrustPacketAuthoringResult`, and a service-level authoring permission helper.
- **D4-53:** If code inspection proves the built-in tool cannot be attached to the default/home assistant without broad migration risk, the implementation may make the tool attachable and test it through a test persona, but it must document what remaining step makes existing home chat route it in production.
- **D4-54:** If a real implementation conflict appears between this context and the T0 gate record, the T0 gate record wins. Update this context before coding further.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing Phase 4.**

### GStack Source Artifacts
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 premise, authoring tool boundary, service-level permission finding, result-state contract, and non-goals.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - canonical prompt, source blocker, `send_discount_offer` decision rules, required fields, tests, and rejection reasons.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - required tool, permission, forced-tool, and integration test coverage.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - ENG-T4 is the direct Phase 4 task; ENG-T5/ENG-T8 constrain lifecycle and tracing boundaries.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - DX-T2/DX-T5 lock result contract and forced-tool permission docs.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - DESIGN-T1/DESIGN-T5 lock chat state templates and runtime-lock copy.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - CEO-T2 preserves role separation.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level V2 decisions and constraints.
- `.planning/REQUIREMENTS.md` - CTP-TOOL-01 through CTP-TOOL-05 are the Phase 4 requirement set.
- `.planning/ROADMAP.md` - Phase 4 goal, inputs, deliverables, acceptance criteria, tests, and dependencies.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 gate answers for source, permission, repo, branch, disclosure, duplicate PR, role separation, and runtime lock.
- `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md` - prior T0 and cross-phase context.
- `.planning/phases/02-generalized-draft-artifact-spec-and-writer/02-CONTEXT.md` - prior writer/runtime artifact context.
- `.planning/phases/03-explicit-slack-source-bundle-intake/03-CONTEXT.md` - prior source-intake context and source result boundaries.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `CONTRIBUTING.md` - engineering best practices: consistency, strict typing, explicit boundaries, fail-loud errors, and no duplicated logic.
- `.planning/codebase/CONVENTIONS.md` and `.planning/codebase/TESTING.md` - codebase conventions and focused test commands.

### Existing Code
- `backend/onyx/server/query_and_chat/models.py` - `SendMessageRequest` compatibility-sensitive surface that must not gain authoring fields.
- `backend/onyx/chat/process_message.py` and `backend/onyx/chat/llm_loop.py` - existing `allowed_tool_ids`/`forced_tool_id` routing behavior.
- `backend/onyx/tools/interface.py`, `models.py`, `built_in_tools.py`, `tool_constructor.py`, and `tool_runner.py` - built-in tool implementation, registration, execution, and response patterns.
- `backend/alembic/versions/f3c9e59c3b07_seed_coding_agent_tool.py` and `backend/alembic/versions/b51c6844d1df_seed_memory_tool.py` - focused built-in tool seeding patterns.
- `backend/onyx/auth/schemas.py`, `backend/onyx/auth/users.py`, `backend/onyx/auth/permissions.py`, and `backend/onyx/db/enums.py` - role and permission patterns.
- `backend/onyx/skills/trust_packet/source_snapshot.py` and `backend/onyx/db/trust_packet_source_snapshot.py` - source snapshot contract Phase 4 must call, not duplicate.
- `backend/onyx/db/trust_packet_generation.py`, `backend/onyx/skills/trust_packet/jobs.py`, and `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` - durable generation state and expiring enqueue behavior Phase 5 will wire.
- `backend/onyx/skills/trust_packet/status.py`, `errors.py`, and `projection.py` - existing status precedence, error owner/retryability, and projection DTO patterns to reuse for result mapping.
- `backend/tests/integration/tests/llm_workflows/test_tool_policy_enforcement.py` - existing forced-tool and allowlist integration coverage pattern.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- The tool system already supports built-in tools via `BUILT_IN_TOOL_MAP`, `Tool` subclasses, Alembic-seeded tool rows, persona associations, `allowed_tool_ids`, and `forced_tool_id`.
- `SendMessageRequest` already exposes `allowed_tool_ids` and `forced_tool_id`; those fields route tool availability but do not prove authorization. This is the exact bypass risk Phase 4 must close.
- Existing tools can receive `user` during construction, but returned tools should not hold long-lived DB sessions. The authoring tool should open short-lived sessions inside the service when it needs DB access.
- Existing trust-packet errors already carry problem, cause, fix, docs URL, retryability, owner, exit code, and UI copy. Authoring states should reuse this shape instead of inventing prose-only errors.
- Existing generation, publisher, and projection state models already have `queued`, `running`, publish permission/stale states, and projection readiness concepts. Phase 4 should map them; Phase 5 should produce them.

### Existing Gaps Phase 4 Must Close
- There is no `TrustPacketAuthoringTool` built-in registration, seed migration, constructor branch, or tool implementation.
- There is no authoring request/result model that names source/run identity, owner, retryability, next action, and no-side-effect guarantees for chat users.
- Tool construction can include or exclude tools by persona, `allowed_tool_ids`, and `forced_tool_id`, but no service-level authoring permission exists.
- Existing projection detail can still be slug-oriented; a Phase 4 result must not send users to a potentially wrong active draft without source/run identity.
- Existing `TrustPacketErrorOwner` still has old pilot-specific owner values such as `SWISH`; Phase 4 can add neutral owner values only if needed for authoring results.

### Established Patterns
- Keep backend models strict and typed. Prefer Pydantic models with `extra="forbid"` and explicit enums.
- Raise or map permission errors through `OnyxError`/`OnyxErrorCode`, not `HTTPException` or raw status codes.
- Put DB operations under `backend/onyx/db/`; service modules call helpers.
- Use `@shared_task` and `expires=` for Celery work, but Phase 4 should not add Celery enqueue behavior unless it explicitly moves Phase 5 scope forward.
- Keep integration tests through the frontend/API boundary where chat behavior is the contract.

### Integration Points
- Home chat routes an LLM tool call to `TrustPacketAuthoringTool`; the central chat request body remains unchanged.
- The authoring tool delegates to a trust-packet authoring service that checks permission first.
- The service consumes Phase 3 source-intake results or existing `source_bundle_hash` records, but it does not reimplement Slack parsing.
- The service returns a `TrustPacketAuthoringResult`; Phase 5 will use the same model when generation, publishing, and projection states become real.
- The reviewed/import runtime lock remains a later server-verified gate. Phase 4 only ensures chat never claims runtime readiness.

</code_context>

<specifics>
## Specific Phase 4 Locks

- Canonical tool concept: `TrustPacketAuthoringTool`.
- Canonical V1 skill: `send_discount_offer`; unsupported slugs are structured invalid requests with no side effects.
- Canonical source input: `source_bundle_hash` or Phase 3-approved Slack source references; broad `#marketing` text is rejected.
- Canonical structure reference: `refund_eligibility`.
- Canonical runtime profile: `whatsapp`.
- Canonical result states: `missing_info`, `permission_denied`, `source_rejected`, `queued`, `generating`, `validation_failed`, `publish_blocked`, `stale_head`, `pr_ready`, `projection_failed`, and `runtime_locked`.
- Canonical permission boundary: admin/curator/global-curator for V1, enforced inside the authoring service before any side effect.
- Canonical forced-tool proof: a basic user can force the tool ID but still gets `permission_denied` and no source snapshot, generation run, PR, projection row, installable skill, or runtime artifact.
- Canonical synchronous behavior: chat returns status only; no synchronous artifact generation, GitHub publishing, projection refresh, or runtime work.

</specifics>

<deferred>
## Deferred Ideas

- Broad Slack discovery, workflow mining, automatic skill suggestions, source ranking, and marketing integration APIs remain outside V2.
- Dedicated skill-authoring permission is deferred unless implemented fully with enum, persistence, group APIs, docs, and tests.
- Durable generation enqueue, idempotency writes, publish/update, exact-head state, and projection mutation are Phase 5.
- Reviewed/import gate verification, import/install/activation, sandbox push, and WhatsApp-agent use are Phase 6 or later.
- New `/app/skills` authoring or approval UI remains rejected for V2.
- Public SDK, standalone CLI, runtime marketplace, and multi-skill catalog remain outside this wedge.

</deferred>

---

*Phase: 4-Gated Chat Authoring Tool and Permission Boundary*
*Context gathered: 2026-05-22*
