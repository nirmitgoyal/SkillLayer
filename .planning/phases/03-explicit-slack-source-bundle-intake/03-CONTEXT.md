# Phase 3: Explicit Slack Source-Bundle Intake - Context

**Gathered:** 2026-05-22
**Status:** Ready for Phase 3 planning after Phase 1/T0 gates and Phase 2 writer context remain authoritative preconditions

<domain>
## Phase Boundary

Phase 3 makes the approved Slack source boundary enforceable for `send_discount_offer`. It accepts only explicit Slack message identities from the approved `#marketing` source boundary or an already-approved bundle, resolves them into bounded source snapshot records, persists safe metadata, and returns fail-closed states before any generation can start.

Phase 3 must not reopen decisions already locked by the May 22 GStack SPEC, `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`, `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md`, or `.planning/phases/02-generalized-draft-artifact-spec-and-writer/02-CONTEXT.md`: existing Onyx home chat remains the future authoring entry point, `send_discount_offer` is the only V2 wedge, explicit Slack source identities or approved bundles are required, `parthgupta812/Skills` is the generated-artifact repo, `skilllayer/<skill_slug>/<source_bundle_hash>` is the branch namespace, GitHub PR review remains mandatory, `/app/skills` remains read-only, and runtime use remains locked until reviewed/import verification passes.

Phase 3 may add typed source intake models, Slack identity parsing, source snapshot metadata persistence, disclosure filtering, source drift checks, and focused tests. It must not connect home chat, register `TrustPacketAuthoringTool`, enqueue generation, publish GitHub PRs, update projection state, import/install/activate a skill, push runtime artifacts, or execute a WhatsApp agent.

</domain>

<decisions>
## Implementation Decisions

### In-Scope Behavior
- **D3-01:** Add a narrow Slack source intake service for trust packets. The service accepts only:
  - Slack permalinks in the `https://...slack.com/archives/<channel_id>/p<message_ts>` shape, including optional `thread_ts`.
  - Structured Slack message identities containing workspace/team identity, channel ID, message timestamp, and optional thread timestamp.
  - An already-approved source bundle represented internally by an existing `source_bundle_hash`.
- **D3-02:** Treat `source_bundle_hash` as the canonical approved bundle ID for Phase 3. Do not invent a second public bundle namespace. A later UI may display a friendly alias, but downstream generation, publish, branch, and projection identity must use the hash.
- **D3-03:** Require stable channel identity, not channel name alone. `#marketing` is a human label; source intake must validate the configured approved channel ID and may persist the channel name for reviewer context. If the approved channel ID is unavailable or the input resolves only to a name, return a missing-info/blocked state.
- **D3-04:** Resolve each explicit Slack input into a bounded source snapshot entry before generation. The entry must include Slack workspace/team identity when available, channel ID, channel name, message timestamp, thread timestamp when applicable, permalink, author metadata only when allowed, approved excerpt, content hash, approved excerpt hash, approver, approval timestamp, allowed scope/data points, and disclosure status.
- **D3-05:** Persist Slack-specific fields as typed snapshot entry metadata, not as ad hoc encoded strings. Add a JSONB-style metadata column only if required, backed by a strict Pydantic model such as `SlackSourceMetadata` with unknown fields rejected.
- **D3-06:** Store only safe review evidence in the persisted approved excerpt. Raw full Slack message text should not be persisted unless it is itself the approved safe excerpt. If disclosure evaluation redacts text, persist the redacted excerpt and record `disclosure_status="redact"`. If disclosure evaluation blocks text, do not create the snapshot.
- **D3-07:** Keep source snapshot creation idempotent for the same skill slug and `source_bundle_hash`. Creating an already-existing approved bundle should return the existing record or a deterministic duplicate state, not create a second equivalent bundle.
- **D3-08:** Change or wrap the current generic snapshot hash behavior so the branch-driving `source_bundle_hash` excludes mutable approval metadata such as approver name and approval timestamp. The hash must include skill slug, Slack source identities, approved excerpt hashes, allowed scope/data points, disclosure statuses, and material source content hashes. Approval metadata remains persisted for review.
- **D3-09:** Treat source content or scope changes as material. Reapproved changed message content, changed approved excerpt, changed allowed scope/data points, changed disclosure status, or changed source identity must produce a different `source_bundle_hash`. Metadata-only reapproval must not create a different branch key.
- **D3-10:** Keep ACL/access drift separate from branch identity. Revoked or inaccessible sources block generation and later publish/projection, but do not create a new branch key merely because access metadata changed.

### Out-of-Scope Temptations
- **D3-11:** Do not accept full Slack channel history, broad channel scans, Slack search terms, unbounded time ranges, natural-language source descriptions, or "use #marketing" as approved evidence.
- **D3-12:** Do not add Slack mining, ranking, source discovery, workflow detection, or automatic campaign inference. The user or an approved upstream process must provide explicit message identities or an approved bundle.
- **D3-13:** Do not use post-generation validation as the primary source gate. Generation must be impossible without a valid approved source snapshot.
- **D3-14:** Do not add home-chat routing, `TrustPacketAuthoringTool`, product-specific fields on `SendMessageRequest`, authoring result copy, or forced-tool permission tests. Those are Phase 4.
- **D3-15:** Do not add Celery generation runs, durable authoring lifecycle state, GitHub publisher calls, PR update policy code, projection rows, or `/app/skills` UI states. Those are Phase 5.
- **D3-16:** Do not implement reviewed/import eligibility, installable skill records, runtime import, activation, sandbox push, WhatsApp-agent wiring, or runtime execution. Those are Phase 6 or later.
- **D3-17:** Do not auto-join private or inaccessible Slack channels to satisfy source intake. Source intake verifies approved evidence using existing accessible credentials; it must not broaden Slack access as a side effect.
- **D3-18:** Do not log raw Slack source text, secrets, customer examples, or unsafe snippets. Logs may include source IDs, channel IDs, hashes, issue codes, and reviewer-safe blocked-state summaries.

### File and Module Boundaries
- **D3-19:** Primary Phase 3 implementation belongs under `backend/onyx/skills/trust_packet/`, preferably in a new focused module such as `slack_source_intake.py` plus narrow additions to `source_snapshot.py`.
- **D3-20:** Generic snapshot/hash changes belong in `backend/onyx/skills/trust_packet/source_snapshot.py`. Keep existing `ApprovedSourceSnapshot` behavior compatible for non-Slack sources where possible, but make the branch-driving hash policy explicit and tested.
- **D3-21:** DB operations belong in `backend/onyx/db/trust_packet_source_snapshot.py` and SQLAlchemy model/migration changes belong in `backend/onyx/db/models.py` and `backend/alembic/versions/` if typed metadata persistence requires schema changes. Do not query or write source snapshot DB rows from service modules directly.
- **D3-22:** Disclosure checks should extend `backend/onyx/skills/trust_packet/disclosure.py` only when the existing checks cannot express the Slack source boundary. Reuse `evaluate_disclosure_text(...)` for secrets, PII-like values, oversized snippets, and prompt-injection text.
- **D3-23:** Reviewer-safe source intake errors should extend existing trust-packet error/status patterns in `backend/onyx/skills/trust_packet/errors.py` rather than adding raw `ValueError` or `HTTPException` to service/API paths.
- **D3-24:** Slack connector code under `backend/onyx/connectors/slack/` may be reused for pure identity helpers, permalink shape, and existing client patterns. Do not modify broad Slack indexing behavior, channel crawling, bot filtering, or connector checkpointing for Phase 3 unless a tiny pure helper extraction is required.
- **D3-25:** Tests belong under `backend/tests/unit/onyx/skills/trust_packet/` for parsing, validation, hash, disclosure, and mocked resolver behavior; DB persistence tests belong under `backend/tests/external_dependency_unit/db/` if schema/helper behavior changes. Do not add Playwright, live Slack, GitHub, or Celery tests for Phase 3.

### Permission and Trust Boundaries
- **D3-26:** Phase 3 source intake is not the authoring permission boundary. It records approval metadata and validates source safety, but Phase 4 owns admin/curator/dedicated skill-authoring permission checks before source snapshot creation is reachable from chat.
- **D3-27:** `approved_by` and per-entry approver fields are evidence metadata, not authentication. A caller must already be authorized by the future service/tool boundary; Phase 3 must still reject missing or empty approver fields.
- **D3-28:** Source approver, business approver, technical reviewer, runtime owner, and chat author remain distinct roles. Phase 3 records source approver/source approval only; it must not infer campaign/business approval, technical review, runtime ownership, or runtime readiness.
- **D3-29:** Slack access through an Onyx connector credential proves retrievability only. It does not prove the message is approved, safe to disclose, or sufficient to support a decision rule.
- **D3-30:** An approved source bundle proves only bounded source evidence for the named skill slug and allowed scope/data points. It does not approve generation, GitHub publish, PR merge, import eligibility, install, activation, sandbox push, or WhatsApp-agent use.
- **D3-31:** Runtime lock remains dominant. No Phase 3 state may use names like `ready`, `installed`, `active`, or `runtime_available`.

### Source, Generation, Publish, and Projection Failure Modes
- **D3-32:** Source intake must fail closed for invalid permalink syntax, unsupported Slack URL host, missing channel ID, missing message timestamp, malformed thread timestamp, missing approved channel identity, channel ID mismatch, channel name mismatch when available, ambiguous shared-channel/team identity, wrong channel, missing source, duplicate source identity, unsupported bundle hash, bundle skill mismatch, and slug/hash mismatch.
- **D3-33:** Source resolution must fail closed for private or inaccessible channel, missing Slack scopes, invalid or revoked token, channel archived when message cannot be verified, message deleted or revoked, message edit/drift without reapproval, thread parent mismatch, reply permalink that cannot be resolved to a unique message, Slack API rate-limit/unavailable state, and connector credential mismatch.
- **D3-34:** Disclosure must fail closed for secrets, Slack/GitHub/API tokens, private keys, prompt-injection text, oversized snippets, unapproved customer examples, and PII/customer-sensitive text that cannot be safely redacted. Redactable email/phone-like values may persist only as redacted safe text with disclosure status recorded.
- **D3-35:** Source conflict must be represented as a reviewer-safe blocked state when two approved messages disagree on discount amount, campaign dates, included/excluded segments, product/category scope, consent/contactability, duplicate-send policy, or precedence. Phase 3 records the conflict; Phase 2/5 generation must not silently invent a rule to resolve it.
- **D3-36:** Generation must not start unless a persisted approved source snapshot exists for `send_discount_offer` and the requested `source_bundle_hash`. Missing, revoked, unsafe, conflicted, changed, or inaccessible source state must surface as missing-source/source-blocked status to later phases.
- **D3-37:** If Phase 3 adds any LLM extraction or classification while resolving source evidence, it must add an explicit `LLMFlow` enum and tests proving no call falls back to `UNTAGGED_INVOKE` or `UNTAGGED_STREAM`. Preferred Phase 3 implementation is deterministic and uses no LLM call.
- **D3-38:** GitHub publish must remain impossible from Phase 3. The only publish-facing guarantee Phase 3 provides is that persisted snapshot data is safe for later artifact writing and PR review, or explicitly blocks if not safe.
- **D3-39:** Projection must remain read-only and unchanged by Phase 3. Later projection code may display only safe/redacted source summaries and must key detail links by `skill_slug` plus `source_bundle_hash` or run identity, not slug alone when multiple bundles exist.
- **D3-40:** Unsafe, revoked, or inaccessible source content must not be written to GitHub artifacts, PR body, logs, projection cache, `/app/skills`, runtime `SKILL.md`, or runtime profile docs.

### Exact Verification Expectations
- **D3-41:** Required unit verification for Phase 3 planning/implementation should start with:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_source_snapshot.py`
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_slack_source_intake.py`
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_disclosure.py`
- **D3-42:** If DB persistence or snapshot metadata changes, also run:
  - `python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/db/test_trust_packet_source_snapshot.py`
  - migration-focused checks for the new Alembic revision if one is created.
- **D3-43:** If Slack connector helper code is touched, also run the focused Slack connector unit tests impacted by permalink or team-aware link behavior:
  - `source .venv/bin/activate && pytest -xv backend/tests/unit/onyx/connectors/slack/test_enterprise_grid.py backend/tests/unit/onyx/connectors/slack/test_message_filtering.py`
- **D3-44:** No integration, Playwright, Celery, live Slack, or GitHub tests are expected for Phase 3 unless implementation crosses the boundaries above. If those tests become necessary, update this context before coding further.
- **D3-45:** Documentation-only verification for this context file is `git diff --check` plus a status review confirming the task added only the Phase 3 context artifact.

### Agent Discretion
- **D3-46:** Downstream agents may choose exact class/helper names, but the concepts must stay recognizable as Slack source identity parsing, Slack source intake/resolution, typed Slack source metadata, approved source snapshot persistence, and stable source-bundle hashing.
- **D3-47:** Downstream agents may decide whether the Slack resolver is a protocol/interface with mocked unit tests or a concrete helper around `slack_sdk.WebClient`, but it must be deterministic under test and must not require live Slack for unit coverage.
- **D3-48:** If code inspection proves the existing snapshot table can persist all required Slack metadata without schema changes while keeping fields typed and queryable enough for later phases, a migration is not required. If typed metadata would otherwise be encoded into `document_id` or `allowed_data_points`, add the metadata column instead.
- **D3-49:** If a real implementation conflict appears between this context and the T0 gate record, the T0 gate record wins. Update this context before coding further.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing Phase 3.**

### GStack Source Artifacts
How to obtain artifacts: these are machine-local GStack exports. In this environment, downstream agents should retrieve these exact filenames from `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/`: `nirmit-main-design-20260522-134624.md`, `nirmit-main-paper-trial-send-discount-offer-20260522-103327.md`, `nirmit-main-eng-review-test-plan-20260522-110035.md`, `nirmit-main-eng-review-test-plan-20260522-092548.md`, `tasks-eng-review-20260522-110403.jsonl`, `tasks-devex-review-20260522-110727.jsonl`, `tasks-design-review-20260522-162355.jsonl`, and `tasks-ceo-review-20260522-161251.jsonl`. Commit or otherwise source-stabilize copies before any CI-dependent use.

- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md` - approved V2 premise, source-bundle boundary, chat-to-PR scope, runtime gate, and non-goals.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-paper-trial-send-discount-offer-20260522-103327.md` - explicit blocker that full `#marketing` history is not a valid source bundle, plus required source identity fields and rejection reasons.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-110035.md` - required Slack source intake tests and cross-service critical path.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-eng-review-test-plan-20260522-092548.md` - earlier engineering notes for missing source, wrong channel, unsafe source text, and stale-head boundaries.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260522-110403.jsonl` - ENG-T3 is the direct Phase 3 task; ENG-T7 and ENG-T8 constrain hash policy and LLM tracing.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260522-110727.jsonl` - DX-T3 and DX-T4 lock canonical source examples and source/run identity expectations.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-design-review-20260522-162355.jsonl` - DESIGN-T2 and DESIGN-T3 lock source approval UX and projection state boundaries.
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260522-161251.jsonl` - CEO-T2 preserves role separation for source approval, business approval, technical review, and runtime ownership.

### Planning and Gate Records
- `.planning/PROJECT.md` - project-level decisions and constraints.
- `.planning/REQUIREMENTS.md` - CTP-SRC-01 through CTP-SRC-05 are the Phase 3 requirement set.
- `.planning/ROADMAP.md` - Phase 3 goal, inputs, deliverables, acceptance criteria, tests, and dependencies.
- `.planning/STATE.md` - current blocked state and accumulated decisions.
- `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` - authoritative T0 gate answers for source, role, repo, branch, disclosure, duplicate PR, and runtime lock.
- `.planning/phases/01-t0-and-source-bundle-gate-finalization/01-CONTEXT.md` - prior context that must not be re-asked or contradicted.
- `.planning/phases/02-generalized-draft-artifact-spec-and-writer/02-CONTEXT.md` - prior writer context and exact Phase 2/3 boundary.

### Repo Instructions
- `AGENTS.md` - repo-local Codex, testing, error handling, Celery, DB, tracing, and PR rules.
- `.planning/codebase/ARCHITECTURE.md` - current Onyx architecture map.
- `.planning/codebase/CONVENTIONS.md` - backend typing, import, error handling, comments, and module conventions.
- `.planning/codebase/INTEGRATIONS.md` - Slack connector and external integration context.
- `.planning/codebase/TESTING.md` - pytest tiering and focused command patterns.
- `CONTRIBUTING.md` - engineering best practices and review expectations.

### Existing Code
- `backend/onyx/skills/trust_packet/source_snapshot.py` - current generic approved source snapshot model, hash behavior, drift comparison, and source-boundary validation.
- `backend/onyx/db/trust_packet_source_snapshot.py` - persistence boundary for source snapshot rows.
- `backend/onyx/db/models.py` - current `TrustPacketSourceSnapshot` and `TrustPacketSourceSnapshotEntry` tables.
- `backend/alembic/versions/f30b8c3d2a41_add_trust_packet_source_snapshots.py` - current source snapshot schema baseline.
- `backend/onyx/skills/trust_packet/schema.py` - `SourceType.SLACK` already exists and `trust_packet.v1` remains the schema.
- `backend/onyx/skills/trust_packet/disclosure.py` - existing disclosure evaluation for secrets, PII-like values, oversized snippets, and prompt-injection text.
- `backend/onyx/connectors/slack/connector.py` - existing Slack document identity, URL normalization, channel/team helpers, and message/thread retrieval patterns.
- `backend/onyx/connectors/slack/utils.py` - existing team-aware Slack message link helper.
- `backend/tests/unit/onyx/skills/trust_packet/test_source_snapshot.py` - current source snapshot hash, duplicate identity, and drift tests.
- `backend/tests/external_dependency_unit/db/test_trust_packet_source_snapshot.py` - current DB source snapshot persistence tests.
- `backend/tests/unit/onyx/connectors/slack/test_enterprise_grid.py` - existing team-aware Slack link tests.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `SourceType.SLACK` already exists in `trust_packet.v1`; Phase 3 does not need a schema version bump just to represent Slack as a source type.
- `ApprovedSourceSnapshot` already provides strict Pydantic validation, duplicate source ID checks, duplicate source identity checks, source IDs, document IDs, and drift comparison. Phase 3 should extend this instead of inventing a parallel snapshot type.
- `TrustPacketSourceSnapshot` and `TrustPacketSourceSnapshotEntry` already persist skill slug, source bundle hash, source ID, source type, connector/credential identity, document identity, chunk/version, content hash, ACL snapshot, allowed data points, approved excerpt, excerpt hash, approver, and revocation timestamp.
- Slack connector documents already use `channel_id__thread_ts` as a document ID shape, and Slack permalinks already encode channel ID and message timestamp. Reuse that identity convention where it helps, but do not hide message/thread/channel metadata inside opaque strings if later phases need it.
- `get_message_link(...)` already handles Enterprise Grid team-aware links and thread query parameters. Phase 3 parser/resolver tests should preserve that shape.
- `evaluate_disclosure_text(...)` already returns allow/redact/block decisions and should be the first disclosure gate for approved excerpts.

### Existing Gaps Phase 3 Must Close
- Current generic snapshots do not explicitly prove Slack workspace/team, channel, message timestamp, thread timestamp, permalink, edit/version identity, author metadata policy, or disclosure status.
- Current `ApprovedSourceSnapshot.compute_snapshot_hash()` includes top-level and per-entry approval metadata. That conflicts with the duplicate-PR policy that metadata-only reapproval should not change the branch-driving hash.
- Current persistence has no typed metadata field for Slack-specific identity. Encoding Slack metadata into `document_id` alone would make later projection and reviewer output brittle.
- Current Slack connector helpers are indexing-oriented and may auto-join channels in some paths. Phase 3 source intake must use explicit verification paths that do not broaden channel access.

### Established Patterns
- Backend models should be strict Pydantic models with `extra="forbid"` and precise fields.
- DB helpers live under `backend/onyx/db/`; service modules should call helpers rather than issuing SQL directly.
- Backend errors visible through APIs should use `OnyxError` or trust-packet error catalog helpers, not `HTTPException` or raw status codes.
- Tests should stay focused and mocked for source parsing/resolver behavior. Live Slack is not required for Phase 3 verification.
- Every LLM call requires explicit `LLMFlow`; Phase 3 should avoid LLM calls unless the implementation proves deterministic parsing is insufficient.

### Integration Points
- Phase 4 will call Phase 3 source intake only after service-level authoring permission passes.
- Phase 5 generation will require a persisted `source_bundle_hash` before enqueue and will use the same hash for idempotency, branch key derivation, and projection identity.
- Phase 5 publisher must receive only safe/redacted source evidence from the Phase 3 snapshot path.
- Phase 6 reviewed/import gate must be able to verify approved source evidence server-side using `skill_slug`, `source_bundle_hash`, source identity metadata, and current drift/revocation state.

</code_context>

<specifics>
## Specific Phase 3 Locks

- Canonical `send_discount_offer` source inputs are Slack permalinks/message IDs from the approved `#marketing` channel identity, or an existing `source_bundle_hash`.
- Canonical Slack identity fields are workspace/team ID or domain when available, channel ID, channel name, message timestamp, optional thread timestamp, permalink, and optional edit/version marker.
- Canonical persisted approved evidence is the approved safe excerpt plus content hash and excerpt hash. Do not persist raw unsafe source text.
- Canonical hash behavior is content/source/scope/disclosure stable: approval metadata changes do not change `source_bundle_hash`; material source/scope/disclosure changes do.
- Canonical blocked states include missing source, wrong channel, private/inaccessible source, deleted/revoked source, ambiguous thread, unsafe disclosure, source conflict, and changed source requiring reapproval.
- Canonical bundle lookup for Phase 3 is by `source_bundle_hash`. Friendly bundle names or aliases are deferred.
- The Phase 3 result should be usable by later chat/tool code as a structured result: accepted source bundle hash, safe source summary, blocked issue codes, retryability, and next action. Exact chat copy is Phase 4.

</specifics>

<deferred>
## Deferred Ideas

- Chat response templates, authoring result copy, `TrustPacketAuthoringTool`, and forced-tool permission tests are Phase 4.
- Durable generation state, Celery enqueue, idempotency, GitHub draft PR create/update, and `/app/skills` projection states are Phase 5.
- Reviewed/import verification, installable skill import, runtime activation, sandbox push, and WhatsApp-agent use are Phase 6 or later.
- Broad Slack search, workflow mining, automatic skill discovery, source ranking, marketing integration APIs, new `/app/skills` authoring UI, pre-PR reviewer board, multi-skill catalog, and fake future skill cards remain out of V2.
- Friendly approved-bundle aliases can be added later if operators need them; the implementation identity remains `source_bundle_hash`.

</deferred>

---

*Phase: 3-Explicit Slack Source-Bundle Intake*
*Context gathered: 2026-05-22*
